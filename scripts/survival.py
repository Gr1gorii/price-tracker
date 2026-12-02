"""Survival analysis of discount labels: how long a label stays on, how soon it comes back, and
whether that cadence explains the empty labels.

Run from the repo root after the dbt build (make dbt):
    uv run --group analysis python scripts/survival.py
Reads fct_label_runs from the dbt database, writes docs/survival_numbers.json and three figures.
"""
import json
import os
import warnings
from pathlib import Path

import duckdb
import matplotlib
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.duration.hazard_regression import PHReg
from statsmodels.duration.survfunc import SurvfuncRight, survdiff
from statsmodels.stats.proportion import proportion_confint

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DB = Path(os.environ.get("BFP_DBT_DB", "dbt/target/bf_prices.duckdb"))
FIG, OUT = Path("docs/figures"), Path("docs/survival_numbers.json")
RNG = np.random.default_rng(2026)
B = 500
WINDOW = 30  # days: the legal reference period
SHOPS = ["toyscenter", "lookfantastic", "notino", "tigota", "unieuro"]  # Euronics showed no labels
NAMES = {"notino": "Notino", "toyscenter": "Toys Center", "lookfantastic": "Lookfantastic",
         "tigota": "Tigotà", "unieuro": "Unieuro"}
COLORS = {"lookfantastic": "#2a78d6", "notino": "#eb6834", "toyscenter": "#1baf7a", "tigota": "#eda100",
          "unieuro": "#6250d6"}
plt.rcParams.update({"figure.dpi": 150, "savefig.dpi": 150, "savefig.bbox": "tight", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e3e3de",
                     "axes.axisbelow": True, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
                     "legend.frameon": False})
R = {}
# log(-log S) confidence bands are undefined where S is 0 or 1; those points are not used
warnings.filterwarnings("ignore", category=RuntimeWarning, module="statsmodels.duration")

if not DB.exists():
    raise SystemExit(f"{DB} not found: run `make dbt` first")
runs = duckdb.connect(str(DB), read_only=True).sql("SELECT * FROM fct_label_runs").df()
for c in ["ended", "left_truncated", "checkable", "no_real_saving", "list_price_based", "started_in_black_week", "label_returned"]:
    runs[c] = runs[c].fillna(False).astype(bool)


def surv_at(sf, t):
    """Kaplan-Meier survival at time t (step function, right-continuous)."""
    i = np.searchsorted(sf.surv_times, t, side="right") - 1
    return 1.0 if i < 0 else float(sf.surv_prob[i])


def km_summary(time, event):
    sf = SurvfuncRight(time, event)
    med = sf.quantile(0.5)
    lo, hi = sf.quantile_ci(0.5)
    r = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 1)
    return sf, {"n": int(len(time)), "events": int(event.sum()), "median": r(med), "median_ci": [r(lo), r(hi)],
                "s7": round(surv_at(sf, 7), 3), "s14": round(surv_at(sf, 14), 3), "s30": round(surv_at(sf, 30), 3)}


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return [round(100 * lo, 1), round(100 * hi, 1)]


def step(ax, sf, color, label, lw=1.8):
    x = np.r_[0, sf.surv_times]
    y = np.r_[1, sf.surv_prob]
    ax.step(x, 100 * y, where="post", color=color, lw=lw, label=label)


# ---------------------------------------------------------------- data
# A run whose start was before the first reading has an unknown duration; a censored run of length
# zero (it started at the last reading) carries no information.
dur = runs[~runs.left_truncated & ~((runs.duration_days == 0) & ~runs.ended)].copy()
R["data"] = {"runs": int(len(runs)), "left_truncated": int(runs.left_truncated.sum()), "duration_sample": int(len(dur)),
             "ended": int(dur.ended.sum()), "products": int(runs.product_id.nunique()),
             "by_shop": runs.groupby("shop").size().to_dict()}

# ---------------------------------------------------------------- A. how long a label stays on
R["duration"] = {}
curves = {}
for s in SHOPS:
    d = dur[dur.shop == s]
    curves[s], R["duration"][s] = km_summary(d.duration_days.to_numpy(), d.ended.to_numpy().astype(int))
_, R["duration"]["all"] = km_summary(dur.duration_days.to_numpy(), dur.ended.to_numpy().astype(int))
chi, p = survdiff(dur.duration_days.to_numpy(), dur.ended.to_numpy().astype(int), dur.shop.to_numpy())
R["duration"]["logrank_shops"] = {"chi2": round(float(chi), 1), "df": len(SHOPS) - 1, "p": float(p)}

# ---------------------------------------------------------------- B. empty and real labels: which end sooner?
chk = dur[dur.checkable].copy()
chk["empty_label"] = chk.no_real_saving.astype(int)
R["empty_vs_real"] = {}
for g, name in [(1, "empty"), (0, "real")]:
    d = chk[chk.empty_label == g]
    _, R["empty_vs_real"][name] = km_summary(d.duration_days.to_numpy(), d.ended.to_numpy().astype(int))
chi, p = survdiff(chk.duration_days.to_numpy(), chk.ended.to_numpy().astype(int), chk.empty_label.to_numpy(),
                  strata=chk.shop.to_numpy())
R["empty_vs_real"]["logrank_stratified_by_shop"] = {"chi2": round(float(chi), 2), "p": float(p)}

# Cox model, a baseline hazard per shop; hazard = rate at which labels are removed.
cx = chk.dropna(subset=["claimed_pct"]).copy()
cx["started_in_black_week"] = cx.started_in_black_week.astype(int)
cx["claimed_10"] = cx.claimed_pct / 10            # hazard ratio per 10 points of announced discount
# list-price based labels are a shop property (all of Lookfantastic), so the shop strata absorb it
cox_x = ["empty_label", "claimed_10", "started_in_black_week"]


def fit_cox(frame):
    m = PHReg(frame.duration_days.to_numpy(), frame[cox_x].to_numpy(dtype=float), status=frame.ended.to_numpy().astype(int),
              strata=frame.shop.to_numpy(), ties="efron")
    return m.fit()


res = fit_cox(cx)
# product bootstrap: one product can have several runs
codes, uniq = pd.factorize(cx.product_id)
groups = [np.flatnonzero(codes == i) for i in range(len(uniq))]
boot = []
for _ in range(B):
    pick = np.concatenate([groups[i] for i in RNG.integers(0, len(groups), len(groups))])
    try:
        boot.append(fit_cox(cx.iloc[pick]).params)
    except (np.linalg.LinAlgError, ValueError):
        continue
boot = np.array(boot)
ci_model = np.exp(res.conf_int())
R["cox"] = {"n": int(len(cx)), "events": int(cx.ended.sum()), "products": int(len(uniq)), "strata": "shop",
            "bootstrap_draws": int(len(boot)), "terms": {}}
for i, name in enumerate(cox_x):
    R["cox"]["terms"][name] = {
        "hr": round(float(np.exp(res.params[i])), 2),
        "ci_model": [round(float(ci_model[i, 0]), 2), round(float(ci_model[i, 1]), 2)],
        "ci_product_bootstrap": [round(float(v), 2) for v in np.exp(np.percentile(boot[:, i], [2.5, 97.5]))],
        "p": float(res.pvalues[i]),
    }
# proportional hazards check: Schoenfeld residuals against the rank of the event time
sch = res.schoenfeld_residuals
ev = ~np.isnan(sch[:, 0])
t_rank = pd.Series(cx.duration_days.to_numpy()[ev]).rank().to_numpy()
R["cox"]["ph_check_spearman"] = {
    name: round(float(pd.Series(sch[ev, i]).corr(pd.Series(t_rank), method="spearman")), 3) for i, name in enumerate(cox_x)}

# ---------------------------------------------------------------- C. how soon a label comes back
gaps = runs[runs.ended & runs.gap_days.notna() & (runs.gap_days >= 0)]
R["gap"] = {}
gap_curves = {}
for s in SHOPS:
    d = gaps[gaps.shop == s]
    gap_curves[s], R["gap"][s] = km_summary(d.gap_days.to_numpy(), d.label_returned.to_numpy().astype(int))
    R["gap"][s]["back_within_30_days"] = round(1 - R["gap"][s]["s30"], 3)
_, R["gap"]["all"] = km_summary(gaps.gap_days.to_numpy(), gaps.label_returned.to_numpy().astype(int))
R["gap"]["all"]["back_within_30_days"] = round(1 - R["gap"]["all"]["s30"], 3)

# ---------------------------------------------------------------- D. does the cadence explain empty labels?
cad = runs[runs.checkable].copy()   # every checked label, including those that started at the last reading
cad["empty_label"] = cad.no_real_saving.astype(int)
cad["recent"] = (cad.days_since_previous_label <= WINDOW).astype(int)   # previous label ended inside the 30-day window
R["cadence"] = {"by_shop": {}}
for s in SHOPS:
    d = cad[cad.shop == s]
    row = {}
    for g, name in [(1, "previous_label_within_30_days"), (0, "no_label_in_previous_30_days")]:
        x = d[d.recent == g]
        row[name] = {"n": int(len(x)), "empty_pct": round(100 * x.empty_label.mean(), 1) if len(x) else None,
                     "ci": wilson(int(x.empty_label.sum()), len(x)) if len(x) else None}
    R["cadence"]["by_shop"][s] = row
for g, name in [(1, "previous_label_within_30_days"), (0, "no_label_in_previous_30_days")]:
    x = cad[cad.recent == g]
    R["cadence"][name] = {"n": int(len(x)), "empty_pct": round(100 * x.empty_label.mean(), 1), "ci": wilson(int(x.empty_label.sum()), len(x))}
# within-shop effect: logistic regression with shop fixed effects, standard errors clustered by product
logit = smf.glm("empty_label ~ recent + C(shop)", data=cad, family=sm.families.Binomial()).fit(
    cov_type="cluster", cov_kwds={"groups": pd.factorize(cad.product_id)[0]})
lo, hi = np.exp(logit.conf_int().loc["recent"])
R["cadence"]["logit_shop_fe"] = {"odds_ratio": round(float(np.exp(logit.params["recent"])), 1),
                                 "ci": [round(float(lo), 1), round(float(hi), 1)], "p": float(logit.pvalues["recent"]),
                                 "n": int(len(cad))}
# the same split used as a rule: "empty if the previous label ended less than 30 days ago"
tp = int(((cad.recent == 1) & (cad.empty_label == 1)).sum())
fp = int(((cad.recent == 1) & (cad.empty_label == 0)).sum())
fn = int(((cad.recent == 0) & (cad.empty_label == 1)).sum())
tn = int(((cad.recent == 0) & (cad.empty_label == 0)).sum())
R["cadence"]["rule"] = {"precision": round(tp / (tp + fp), 3), "recall": round(tp / (tp + fn), 3),
                        "accuracy": round((tp + tn) / len(cad), 3), "tp": tp, "fp": fp, "fn": fn, "tn": tn}
bins = [0, 2, 7, 14, 30, np.inf]
blabels = ["0 to 2", "2 to 7", "7 to 14", "14 to 30", "over 30 or none"]  # days
cad["since"] = pd.cut(cad.days_since_previous_label.fillna(np.inf), bins, labels=blabels, include_lowest=True)
R["cadence"]["by_days_since_previous"] = {
    b: {"n": int(len(x)), "empty_pct": round(100 * x.empty_label.mean(), 1), "ci": wilson(int(x.empty_label.sum()), len(x))}
    for b, x in cad.groupby("since", observed=False) if len(x)}

# ---------------------------------------------------------------- E. the price when the label comes off
after = runs[runs.ended & runs.price_change_after_pct.notna()]
R["price_after"] = {s: {"n": int(len(x)), "median_change_pct": round(float(x.price_change_after_pct.median()), 1),
                        "up_pct": round(100 * (x.price_change_after_pct > 1).mean(), 1),
                        "down_pct": round(100 * (x.price_change_after_pct < -1).mean(), 1)}
                    for s, x in after.groupby("shop")}

OUT.write_text(json.dumps(R, indent=1, ensure_ascii=False, default=float))
print(json.dumps(R, indent=1, ensure_ascii=False, default=float))

# ---------------------------------------------------------------- figures
fig, ax = plt.subplots(figsize=(8, 3.8))
for s in SHOPS:
    st = R["duration"][s]
    step(ax, curves[s], COLORS[s], f"{NAMES[s]} (median {st['median']:g} d, n={st['n']})")
ax.set_xlim(0, 40)
ax.set_ylim(0, 101)
ax.set_xlabel("days since the label appeared")
ax.set_ylabel("% of labels still on")
ax.set_title("How long a discount label stays on (Kaplan-Meier)")
ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1))
fig.savefig(FIG / "surv_duration.png")
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 3.8))
for s in SHOPS:
    st = R["gap"][s]
    step(ax, gap_curves[s], COLORS[s], f"{NAMES[s]} ({100 * st['back_within_30_days']:.0f}% back within 30 d)")
ax.axvline(WINDOW, color="#1b1b1b", lw=0.8)
ax.text(WINDOW + 0.7, 99, "30 days:\nthe legal\nreference\nperiod", fontsize=8, va="top")
ax.set_xlim(0, 60)
ax.set_ylim(0, 101)
ax.set_xlabel("days since the label was removed")
ax.set_ylabel("% of products without a new label")
ax.set_title("How soon a removed label comes back (Kaplan-Meier)")
ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1))
fig.savefig(FIG / "surv_gap.png")
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 3.6))
rows = R["cadence"]["by_days_since_previous"]
xs = np.arange(len(rows))
vals = [v["empty_pct"] for v in rows.values()]
err = np.array([[v["empty_pct"] - v["ci"][0], v["ci"][1] - v["empty_pct"]] for v in rows.values()]).T
ax.bar(xs, vals, width=0.55, color="#2a78d6")
ax.errorbar(xs, vals, yerr=err, fmt="none", ecolor="#1b1b1b", lw=1, capsize=3)
ax.grid(axis="x", visible=False)
ax.set_xticks(xs, [f"{k if k != 'over 30 or none' else 'over 30 or no earlier label'}\n{v['n']} labels" for k, v in rows.items()],
              fontsize=8.5)
ax.set_ylim(0, 100)
ax.set_xlabel("days since the product's previous label ended")
ax.set_ylabel("% of labels with no real saving")
ax.set_title("A label that follows a recent one is almost always empty")
fig.savefig(FIG / "surv_cadence.png")
plt.close(fig)
print("figures written")
