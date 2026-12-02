"""Data science: Black Week price effect with product fixed effects, and a detector for empty discount labels.

Run from the repo root:  uv run --group analysis python scripts/ds_models.py
Writes docs/figures/ds_*.png and docs/ds_numbers.json (used by docs/data-science.md).
"""
import json
from datetime import date
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from bfp import compliance  # noqa: E402
from bfp.config import ComplianceSettings, Paths  # noqa: E402

FIG, OUT = Path("docs/figures"), Path("docs/ds_numbers.json")
RNG = np.random.default_rng(7)
B = 1000
NAMES = {"notino": "Notino", "toyscenter": "Toys Center", "lookfantastic": "Lookfantastic",
         "tigota": "Tigotà", "unieuro": "Unieuro", "euronics": "Euronics"}
COLORS = {"lookfantastic": "#2a78d6", "notino": "#eb6834", "toyscenter": "#1baf7a", "tigota": "#eda100",
          "euronics": "#e87ba4", "unieuro": "#6250d6"}
BASE = (date(2026, 10, 21), date(2026, 11, 19))
BW = (date(2026, 11, 20), date(2026, 12, 1))
R = {}
plt.rcParams.update({"figure.dpi": 150, "savefig.dpi": 150, "savefig.bbox": "tight", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e3e3de",
                     "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left", "legend.frameon": False})

df = compliance.load_ok_observations(Paths())
df["has_disc"] = compliance.has_discount(df)

# ------------------------------------------------------------------ A. price effect with product fixed effects
p = df[df.purchasable & (df.local_date >= BASE[0]) & (df.local_date <= BW[1])]
d = p.groupby(["shop", "url", "local_date"]).agg(price=("price", "min"), label=("has_disc", "max")).reset_index()
d["lp"] = np.log(d.price)
base_mean = d[d.local_date <= BASE[1]].groupby("url").lp.mean().rename("fe")
d = d.join(base_mean, on="url").dropna(subset=["fe"])
d["dev"] = d.lp - d.fe          # within-product deviation from its own baseline level
d["bw"] = d.local_date >= BW[0]
days = sorted(d.local_date.unique())


def boot_products(frame, fn):
    """Percentile 95% CI of fn(frame) when products are resampled with replacement."""
    urls = frame.url.unique()
    idx = {u: g.index.to_numpy() for u, g in frame.groupby("url")}
    out = []
    for _ in range(B):
        pick = RNG.choice(urls, len(urls))
        out.append(fn(frame.loc[np.concatenate([idx[u] for u in pick])]))
    return np.percentile(out, [2.5, 97.5], axis=0)


effect, event = {}, {}
for s, g in d.groupby("shop"):
    per_product = g[g.bw].groupby("url").dev.mean()          # each product's average Black Week deviation
    est = per_product.mean()
    lo, hi = np.percentile([RNG.choice(per_product.to_numpy(), len(per_product)).mean() for _ in range(B)], [2.5, 97.5])
    # labelled vs unlabelled products in Black Week (labelled = label on at least half of its Black Week days)
    lab = g[g.bw].groupby("url").label.mean() >= 0.5
    diff = per_product[lab].mean() - per_product[~lab].mean() if lab.any() and (~lab).any() else np.nan
    dd = []
    if lab.sum() >= 10 and (~lab).sum() >= 10:
        a, b = per_product[lab].to_numpy(), per_product[~lab].to_numpy()
        dd = np.percentile([RNG.choice(a, len(a)).mean() - RNG.choice(b, len(b)).mean() for _ in range(B)], [2.5, 97.5])
    pc = lambda x: round(float((np.exp(x) - 1) * 100), 2)
    effect[s] = {"products": int(len(per_product)), "effect_pct": pc(est), "ci": [pc(lo), pc(hi)],
                 "labelled_products": int(lab.sum()), "unlabelled_products": int((~lab).sum()),
                 "labelled_pct": pc(per_product[lab].mean()) if lab.any() else None,
                 "unlabelled_pct": pc(per_product[~lab].mean()) if (~lab).any() else None,
                 "labelled_minus_unlabelled_pts": round(float(diff * 100), 2) if not np.isnan(diff) else None,
                 "diff_ci_pts": [round(float(x * 100), 2) for x in dd] if len(dd) else None}
    daily = g.groupby("local_date").dev.mean()
    ci = boot_products(g, lambda f, days=daily.index: f.groupby("local_date").dev.mean().reindex(days).to_numpy())
    event[s] = {"day": [str(x) for x in daily.index], "pct": list(np.round((np.exp(daily.to_numpy()) - 1) * 100, 2)),
                "lo": list(np.round((np.exp(ci[0]) - 1) * 100, 2)), "hi": list(np.round((np.exp(ci[1]) - 1) * 100, 2))}
    print(s, effect[s])
R["price_effect"] = effect

fig, axes = plt.subplots(2, 3, figsize=(11, 5.2), sharex=True)
for ax, s in zip(axes.flat, ["toyscenter", "lookfantastic", "notino", "tigota", "euronics", "unieuro"], strict=False):
    e = event[s]
    x = pd.to_datetime(e["day"])
    ax.axvspan(pd.Timestamp(BW[0]), pd.Timestamp(BW[1]) + pd.Timedelta(days=1), color="#f4e7b8", lw=0)
    ax.fill_between(x, e["lo"], e["hi"], color=COLORS[s], alpha=0.25, lw=0)
    ax.plot(x, e["pct"], color=COLORS[s], lw=1.8)
    ax.axhline(0, color="#1b1b1b", lw=0.8)
    ax.set_title(f"{NAMES[s]}: {effect[s]['effect_pct']:+.1f}% in Black Week", fontsize=10)
    ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(bymonthday=[1, 15]))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
for ax in axes[:, 0]:
    ax.set_ylabel("% vs own baseline")
fig.suptitle("Within-product price change against each product's 21 Oct to 19 Nov average (band: 95% CI, products resampled)",
             x=0.01, ha="left", fontweight="bold", fontsize=11)
fig.tight_layout()
fig.savefig(FIG / "ds_event_study.png")
plt.close(fig)

# ------------------------------------------------------------------ B. detecting empty discount labels from the page alone
obs = compliance.filter_dates(compliance.check(df, ComplianceSettings()), *BW)
eps = compliance.episodes(obs).reset_index()
eps = eps[eps.verdict != "insufficient_history"].copy()
eps["y"] = (eps.honest_discount * 100 <= 0.5).astype(int)               # no real saving against the 30-day low
eps["claimed"] = eps.claimed_discount * 100
eps["list_price_based"] = (eps.reference_source == "pct_implied").astype(int)
eps["shows_low30"] = eps.displayed_low30_price.notna().astype(int)
eps["low30_to_price"] = (eps.displayed_low30_price / eps.price).fillna(0)  # 0 when the shop shows no 30-day price
eps["low30_to_ref"] = (eps.displayed_low30_price / eps.reference_used).fillna(0)
eps["log_price"] = np.log(eps.price)
eps["start_day"] = (pd.to_datetime(eps.episode_start).dt.tz_convert("Europe/Rome").dt.date.map(lambda x: (x - BW[0]).days))
num = ["claimed", "list_price_based", "shows_low30", "low30_to_price", "low30_to_ref", "log_price", "start_day"]
R["classifier_data"] = {"labels": len(eps), "positives": int(eps.y.sum()), "positive_rate": round(float(eps.y.mean()), 3),
                        "products": int(eps.url.nunique())}


def models(with_shop, num=num):
    cat = ["category"] + (["shop"] if with_shop else [])
    pre = ColumnTransformer([("num", StandardScaler(), num), ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])
    pre_tree = ColumnTransformer([("num", "passthrough", num), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat)])
    return {"logistic regression": make_pipeline(pre, LogisticRegression(max_iter=2000, C=1.0)),
            "gradient boosting": make_pipeline(pre_tree, HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300, random_state=0))}


def evaluate(split_name, splits, with_shop, features=num):
    res = {}
    for name, m in models(with_shop, features).items():
        prob = np.full(len(eps), np.nan)
        for tr, te in splits:
            m.fit(eps.iloc[tr], eps.y.iloc[tr])
            prob[te] = m.predict_proba(eps.iloc[te])[:, 1]
        ok = ~np.isnan(prob)
        y = eps.y.to_numpy()[ok]
        res[name] = {"roc_auc": round(float(roc_auc_score(y, prob[ok])), 3), "pr_auc": round(float(average_precision_score(y, prob[ok])), 3),
                     "brier": round(float(brier_score_loss(y, prob[ok])), 3), "accuracy": round(float(((prob[ok] >= 0.5) == y).mean()), 3),
                     "prob": prob}
    return res


gkf = list(GroupKFold(n_splits=5).split(eps, eps.y, groups=eps.url))
cv = evaluate("group k-fold by product", gkf, with_shop=True)
shops = [s for s in ["lookfantastic", "toyscenter", "notino", "tigota"]]
loso = {}
for s in shops:
    te = np.where(eps.shop == s)[0]
    tr = np.where(eps.shop != s)[0]
    r = evaluate(f"leave {s} out", [(tr, te)], with_shop=False)
    y = eps.y.to_numpy()[te]
    loso[s] = {k: {kk: vv for kk, vv in v.items() if kk != "prob"} for k, v in r.items()}
    loso[s]["positive_rate"] = round(float(y.mean()), 3)
    loso[s]["n"] = int(len(te))

# baselines: always predict the prior, and a page rule a shopper could apply
prior = eps.y.mean()
rule = ((eps.shows_low30 == 1) & (eps.displayed_low30_price <= eps.price * 1.005)) | (eps.list_price_based == 1)
R["baselines"] = {"prior_brier": round(float(brier_score_loss(eps.y, np.full(len(eps), prior))), 3),
                  "rule": {"definition": "shop shows a 30-day low at or below today's price, or the % is counted from a list price",
                           "accuracy": round(float((rule.astype(int) == eps.y).mean()), 3),
                           "precision": round(float(eps.y[rule].mean()), 3), "recall": round(float(rule[eps.y == 1].mean()), 3)}}
R["cv_group_kfold"] = {k: {kk: vv for kk, vv in v.items() if kk != "prob"} for k, v in cv.items()}
R["leave_one_shop_out"] = loso
print(json.dumps(R["cv_group_kfold"], indent=1), json.dumps(loso, indent=1), R["baselines"])

# ablation: without the start day (this year's promo calendar) and without the shop
abl = {}
for name, feats, with_shop in [("all features", num, True), ("without start day", [c for c in num if c != "start_day"], True),
                               ("without shop", num, False), ("without start day and shop", [c for c in num if c != "start_day"], False)]:
    r = evaluate(name, gkf, with_shop, feats)
    abl[name] = {k: v["roc_auc"] for k, v in r.items()}
R["ablation_roc_auc"] = abl
print(abl)

# permutation importance of the boosted model, scored on the held-out fold
X = eps[num + ["category", "shop"]]
imp_rows = []
for k, (tr, te) in enumerate(gkf):
    m = models(True)["gradient boosting"].fit(X.iloc[tr], eps.y.iloc[tr])
    pi = permutation_importance(m, X.iloc[te], eps.y.iloc[te], scoring="roc_auc", n_repeats=20, random_state=k)
    imp_rows.append(pd.Series(pi.importances_mean, index=X.columns))
imp = pd.concat(imp_rows, axis=1).mean(axis=1).sort_values()
R["permutation_importance_auc_drop"] = {k: round(float(v), 4) for k, v in imp.items()}

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.8))
for name, col in [("logistic regression", "#2a78d6"), ("gradient boosting", "#eb6834")]:
    fpr, tpr, _ = roc_curve(eps.y, cv[name]["prob"])
    ax1.plot(fpr, tpr, color=col, lw=2, label=f"{name} (AUC {cv[name]['roc_auc']:.2f})")
ax1.plot([0, 1], [0, 1], color="#9a9a94", lw=1)
ax1.set_xlabel("false positive rate")
ax1.set_ylabel("true positive rate")
ax1.set_title("ROC, 5-fold cross-validation grouped by product")
ax1.legend(loc="lower right", fontsize=8.5)
labels_map = {"claimed": "announced %", "list_price_based": "% counted from list price", "shows_low30": "shop shows a 30-day price",
              "low30_to_price": "shown 30-day price / price", "low30_to_ref": "shown 30-day price / reference",
              "log_price": "price level", "start_day": "start day in Black Week", "category": "category", "shop": "shop"}
ax2.barh([labels_map[c] for c in imp.index], imp.values, color="#2a78d6")
ax2.set_xlabel("drop in ROC AUC when the feature is shuffled")
ax2.set_title("Permutation importance, gradient boosting")
fig.tight_layout()
fig.savefig(FIG / "ds_classifier.png")
plt.close(fig)

OUT.write_text(json.dumps(R, indent=1, default=float))
print("->", OUT)
