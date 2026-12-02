"""Statistics and figures for docs/report.md.

Run from the repo root:  uv run python scripts/report.py
Writes docs/figures/*.png and docs/report_numbers.json. Takes a few minutes (the checker runs once per sensitivity variant).
"""
import json
import math
from datetime import date
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from bfp import compliance  # noqa: E402
from bfp.config import ComplianceSettings, Paths  # noqa: E402

FIG = Path("docs/figures")
FIG.mkdir(parents=True, exist_ok=True)
OUT = Path("docs/report_numbers.json")
RNG = np.random.default_rng(2026)
B = 2000

SHOPS = ["lookfantastic", "toyscenter", "notino", "tigota", "unieuro", "euronics"]
LABELLED = ["lookfantastic", "toyscenter", "notino", "tigota"]
NAMES = {"notino": "Notino", "toyscenter": "Toys Center", "lookfantastic": "Lookfantastic",
         "tigota": "Tigotà", "unieuro": "Unieuro", "euronics": "Euronics", "all": "All"}
WIN = (date(2026, 11, 20), date(2026, 12, 1))
PRE = (date(2026, 10, 21), date(2026, 11, 19))
BASE = (date(2026, 10, 5), date(2026, 11, 15))
BF, CM = date(2026, 11, 27), date(2026, 11, 30)

BLUE, ORANGE, GREY, RED, INK, MUTED = "#2a78d6", "#eb6834", "#c3c2b7", "#e34948", "#1b1b1b", "#6b6b66"
plt.rcParams.update({
    "figure.dpi": 150, "savefig.dpi": 150, "savefig.bbox": "tight", "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e3e3de",
    "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.edgecolor": "#9a9a94", "axes.titlesize": 11,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "legend.frameon": False,
})
R = {}


# ---------------------------------------------------------------- helpers
def wilson(k, n, z=1.96):
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round((c - h) * 100, 1), round((c + h) * 100, 1))


def cluster_boot(e, values):
    """95% percentile CI of a statistic, resampling products (a product can have several label episodes).

    values: dict name -> numpy array aligned with e; the statistic is given as (name, function of that array).
    """
    codes, uniq = pd.factorize(e.url)
    order = np.argsort(codes, kind="stable")
    starts = np.searchsorted(codes[order], np.arange(len(uniq)))
    ends = np.append(starts[1:], len(codes))
    groups = [order[a:b] for a, b in zip(starts, ends, strict=False)]
    if len(groups) < 5:
        return {k: (math.nan, math.nan) for k in values}
    draws = {k: [] for k in values}
    for _ in range(B):
        pick = np.concatenate([groups[i] for i in RNG.integers(0, len(groups), len(groups))])
        for k, (arr, fn) in values.items():
            draws[k].append(fn(arr[pick]))
    return {k: tuple(round(float(v), 1) for v in np.percentile(d, [2.5, 97.5])) for k, d in draws.items()}


def sign_test(diff):
    """Two-sided sign test, normal approximation with continuity correction."""
    pos, neg = int((diff > 0.5).sum()), int((diff < -0.5).sum())
    n = pos + neg
    if n == 0:
        return pos, neg, 1.0
    z = (abs(pos - neg) - 1) / math.sqrt(n)
    return pos, neg, math.erfc(z / math.sqrt(2))


def run_check(df, **kw):
    cs = ComplianceSettings(**kw)
    eps = compliance.episodes(compliance.filter_dates(compliance.check(df, cs), *WIN))
    eps = eps.reset_index()
    eps["claim"] = eps.claimed_discount * 100
    eps["real"] = eps.honest_discount * 100
    return eps


def summarise(e):
    return {"labels": len(e), "products": int(e.url.nunique()),
            "claim_median": round(float(e.claim.median()), 1), "real_median": round(float(e.real.median()), 1),
            "above_pct": round(float(e.flag_reference_above_low30.mean() * 100), 1),
            "zero_pct": round(float((e.real <= 0.5).mean() * 100), 1),
            "truthful_pct": round(float((e.real >= e.claim - 1).mean() * 100), 1),
            "bump_pct": round(float(e.flag_price_bump.mean() * 100), 1)}


# ---------------------------------------------------------------- data
paths = Paths()
df = compliance.load_ok_observations(paths)
df["has_disc"] = compliance.has_discount(df)
R["data"] = {"observations": int(len(df)), "urls": int(df.url.nunique()), "slots": int(df.slot.nunique()),
             "first": str(df.local_date.min()), "last": str(df.local_date.max()),
             "products_configured": int(len(pd.read_csv("config/products.csv"))),
             "by_shop": df.groupby("shop").agg(obs=("url", "size"), urls=("url", "nunique")).to_dict("index")}

# collection runs per shop and half-day
runs = {}
for s, g in df.groupby("shop"):
    keys = {(sl[:10], 0 if int(sl[11:13]) < 14 else 1) for sl in g.slot.unique()}
    first = min(keys)
    days = pd.date_range(df.local_date.min(), df.local_date.max()).date
    exp = [(str(d), h) for d in days for h in (0, 1) if (str(d), h) >= first]
    runs[s] = {"expected": len(exp), "collected": sum(k in keys for k in exp), "grid": [[str(d), h, (str(d), h) in keys, (str(d), h) >= first] for d in days for h in (0, 1)]}
R["runs"] = {s: {k: v for k, v in r.items() if k != "grid"} for s, r in runs.items()}
R["runs_total"] = {"expected": sum(r["expected"] for r in runs.values()), "collected": sum(r["collected"] for r in runs.values())}

# ---------------------------------------------------------------- main analysis: label episodes
print("checker: baseline")
eps = run_check(df)
elig = eps[eps.verdict != "insufficient_history"].copy()
R["episodes"] = {"all_in_window": len(eps), "eligible": len(elig), "insufficient_history": int((eps.verdict == "insufficient_history").sum())}

claims = {}
for s in LABELLED + ["unieuro", "all"]:
    e = elig if s == "all" else elig[elig.shop == s]
    if len(e) == 0:
        continue
    row = summarise(e)
    if len(e) >= 20:
        ci = cluster_boot(e, {
            "claim_ci": (e.claim.to_numpy(), np.median), "real_ci": (e.real.to_numpy(), np.median),
            "above_ci": (e.flag_reference_above_low30.to_numpy(dtype=float) * 100, np.mean),
            "zero_ci": ((e.real <= 0.5).to_numpy(dtype=float) * 100, np.mean)})
        row.update(ci)
        per_product = e.groupby("url").apply(lambda g: (g.claim - g.real).mean(), include_groups=False)
        pos, neg, p = sign_test(per_product)
        row["sign_test"] = {"products_claim_above_real": pos, "products_claim_below_real": neg, "p": p}
        row["gap_median"] = round(float((e.claim - e.real).median()), 1)
    own = e.dropna(subset=["displayed_low30_price"])
    row["own_low30_shown"] = int(len(own))
    row["own_low30_below_ref_pct"] = round(float((own.displayed_low30_price < own.reference_used * 0.99).mean() * 100), 1) if len(own) else None
    row["list_price_based_pct"] = round(float((e.reference_source == "pct_implied").mean() * 100), 1)
    claims[s] = row
R["claims"] = claims

cats = {}
for c, e in elig.groupby("category"):
    cats[c] = summarise(e)
R["claims_by_category"] = cats

# ---------------------------------------------------------------- sensitivity
variants = [
    ("baseline: tolerance 1%, 25 history days, in-stock prices", {}),
    ("reference tolerance 0.5%", {"reference_tolerance": 0.005}),
    ("reference tolerance 2%", {"reference_tolerance": 0.02}),
    ("reference tolerance 5%", {"reference_tolerance": 0.05}),
    ("at least 20 history days", {"min_history_days": 20}),
    ("at least 28 history days", {"min_history_days": 28}),
    ("out-of-stock prices count too", {"in_stock_only": False}),
]
sens = []
for name, kw in variants:
    if kw:
        print("checker:", name)
        e = run_check(df, **kw)
        e = e[e.verdict != "insufficient_history"]
    else:
        e = elig
    row = {"variant": name, **summarise(e)}
    for s in LABELLED:
        row[f"above_{s}"] = round(float(e[e.shop == s].flag_reference_above_low30.mean() * 100), 1)
    sens.append(row)
e = elig[elig.reference_source != "pct_implied"]
sens.append({"variant": "only labels with a crossed-out previous price (no list-price %)", **summarise(e),
             **{f"above_{s}": (round(float(e[e.shop == s].flag_reference_above_low30.mean() * 100), 1) if (e.shop == s).any() else None) for s in LABELLED}})
R["sensitivity"] = sens

# ---------------------------------------------------------------- shopper view: cheaper than the month before?
p = df[df.purchasable]


def shopper(pre, day_range, thr=0.01):
    low = p[(p.local_date >= pre[0]) & (p.local_date <= pre[1])].groupby("url").price.min().rename("pre")
    dm = p[(p.local_date >= day_range[0]) & (p.local_date <= day_range[1])].groupby(["shop", "url", "local_date"]).price.min()
    dm = dm.rename("dm").reset_index().join(low, on="url").dropna()
    dm["r"] = dm.dm / dm.pre
    dm["cls"] = np.where(dm.r < 1 - thr, "cheaper", np.where(dm.r > 1 + thr, "pricier", "same"))
    return dm


dm = shopper(PRE, (WIN[0], WIN[1]))
view = {}
for day, tag in [(BF, "black_friday"), (CM, "cyber_monday")]:
    t = dm[dm.local_date == day]
    view[tag] = {}
    for s in SHOPS + ["all"]:
        x = t if s == "all" else t[t.shop == s]
        n = len(x)
        k_c, k_p = int((x.cls == "cheaper").sum()), int((x.cls == "pricier").sum())
        view[tag][s] = {"n": n, "cheaper": round(k_c / n * 100, 1), "cheaper_ci": wilson(k_c, n),
                        "pricier": round(k_p / n * 100, 1), "pricier_ci": wilson(k_p, n),
                        "same": round((n - k_c - k_p) / n * 100, 1),
                        "median_cut": round(float((1 - x.r[x.cls == "cheaper"]).median() * 100), 1) if k_c else None,
                        "median_rise": round(float((x.r[x.cls == "pricier"] - 1).median() * 100), 1) if k_p else None,
                        "basket": round(float(x.dm.sum() / x.pre.sum() * 100 - 100), 1)}
R["shopper_view"] = view
heat = dm.groupby(["shop", "local_date"]).cls.apply(lambda c: (c == "cheaper").mean() * 100).unstack()
R["daily_cheaper"] = {s: {str(d): round(float(v), 1) for d, v in heat.loc[s].items()} for s in heat.index}

shop_sens = []
for name, pre, thr in [("baseline: month before = 21 Oct to 19 Nov, threshold 1%", PRE, 0.01),
                       ("threshold 0.5%", PRE, 0.005), ("threshold 2%", PRE, 0.02),
                       ("month before = 14 Oct to 13 Nov", (date(2026, 10, 14), date(2026, 11, 13)), 0.01)]:
    t = shopper(pre, (BF, BF), thr)
    shop_sens.append({"variant": name, "n": len(t), "cheaper": round(float((t.cls == "cheaper").mean() * 100), 1),
                      "pricier": round(float((t.cls == "pricier").mean() * 100), 1)})
R["shopper_sensitivity"] = shop_sens

# price index
daily = df.groupby(["shop", "url", "local_date"]).agg(price=("price", "median"), disc=("has_disc", "max")).reset_index()
base = daily[(daily.local_date >= BASE[0]) & (daily.local_date <= BASE[1])].groupby("url").price.median().rename("base")
daily = daily.join(base, on="url")
daily["rel"] = daily.price / daily.base * 100
idx = daily[daily.local_date >= BASE[0]].groupby(["shop", "local_date"]).agg(index=("rel", "median"), labelled=("disc", "mean")).reset_index()

# ---------------------------------------------------------------- figures
def save(fig, name):
    fig.savefig(FIG / name)
    plt.close(fig)
    print("figure", name)


# 1. claimed vs real
fig, ax = plt.subplots(figsize=(7.5, 3.6))
order = LABELLED + ["all"]
for i, s in enumerate(order):
    c = claims[s]
    yy = len(order) - 1 - i
    ax.plot([c["real_median"], c["claim_median"]], [yy, yy], color=GREY, lw=3, zorder=1)
    ax.errorbar(c["claim_median"], yy, xerr=[[c["claim_median"] - c["claim_ci"][0]], [c["claim_ci"][1] - c["claim_median"]]],
                fmt="o", color=ORANGE, ms=8, capsize=3, zorder=3, label="announced (median)" if i == 0 else None)
    ax.errorbar(c["real_median"], yy + 0.12, xerr=[[c["real_median"] - c["real_ci"][0]], [c["real_ci"][1] - c["real_median"]]],
                fmt="o", color=BLUE, ms=8, capsize=3, zorder=3, label="real, vs 30-day low (median)" if i == 0 else None)
ax.set_yticks(range(len(order)), [f"{NAMES[s]} (n={claims[s]['labels']})" for s in reversed(order)])
ax.set_xlabel("discount, % (95% CI, bootstrap over products)")
ax.set_xlim(-2, 36)
ax.set_title("Announced vs real discount, Black Week labels (20 Nov to 1 Dec 2026)")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=9)
save(fig, "fig1_announced_vs_real.png")

# 2. distribution of real discounts
fig, axes = plt.subplots(1, 4, figsize=(11, 3.1), sharey=True)
bins = np.arange(-42.5, 65, 5)
for ax, s in zip(axes, LABELLED, strict=False):
    e = elig[elig.shop == s]
    ax.hist(e.real.clip(-40, 60), bins=bins, color=BLUE, edgecolor="white")
    ax.axvline(0, color=INK, lw=1)
    ax.axvline(e.claim.median(), color=ORANGE, lw=2, ls="-")
    ax.set_title(f"{NAMES[s]} (n={len(e)})", fontsize=10)
    ax.set_xlabel("real discount, %")
axes[0].set_ylabel("labels")
axes[0].text(0.98, 0.95, "orange line:\nmedian announced", transform=axes[0].transAxes, ha="right", va="top", fontsize=8, color=MUTED)
fig.suptitle("Distribution of real discounts (negative = more expensive than the 30-day low)", x=0.01, y=1.06, ha="left", fontweight="bold", fontsize=11)
save(fig, "fig2_real_discount_distribution.png")

# 3. how labels relate to the rule
fig, ax = plt.subplots(figsize=(7.5, 3.4))
metrics = [("above_pct", "reference above the 30-day low", RED), ("bump_pct", "price rose 10%+ in the 30 days before", ORANGE), ("zero_pct", "real discount 0% or worse", MUTED)]
w = 0.25
for j, (k, lab, col) in enumerate(metrics):
    vals = [claims[s][k] for s in LABELLED]
    ax.barh(np.arange(len(LABELLED)) + (j - 1) * w, vals, height=w, color=col, label=lab)
    if k == "above_pct":
        for i, s in enumerate(LABELLED):
            lo, hi = claims[s]["above_ci"]
            ax.plot([lo, hi], [i - w, i - w], color=INK, lw=1)
ax.set_yticks(range(len(LABELLED)), [NAMES[s] for s in LABELLED])
ax.invert_yaxis()
ax.set_xlim(0, 100)
ax.set_xlabel("% of labels (black line: 95% CI for the first measure)")
ax.set_title("Share of Black Week labels by flag")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.3), ncol=3, fontsize=8.5)
save(fig, "fig3_label_flags.png")

# 4. cheaper than the month before
fig, ax = plt.subplots(figsize=(7.5, 3.4))
order = sorted(SHOPS, key=lambda s: -view["black_friday"][s]["cheaper"]) + ["all"]
left = np.zeros(len(order))
for k, col, lab in [("cheaper", BLUE, "cheaper (by 1%+)"), ("same", GREY, "same (within 1%)"), ("pricier", RED, "more expensive")]:
    vals = np.array([view["black_friday"][s][k] for s in order])
    ax.barh(range(len(order)), vals, left=left, color=col, label=lab, edgecolor="white")
    for i, v in enumerate(vals):
        if v >= 7:
            ax.text(left[i] + v / 2, i, f"{v:.0f}", ha="center", va="center", fontsize=8.5, color="white" if k != "same" else INK)
    left += vals
ax.set_yticks(range(len(order)), [f"{NAMES[s]} (n={view['black_friday'][s]['n']})" for s in order])
ax.invert_yaxis()
ax.set_xlim(0, 100)
ax.set_xlabel("% of products in stock")
ax.set_title("Black Friday price vs lowest price of 21 Oct to 19 Nov")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.27), ncol=3, fontsize=8.5)
save(fig, "fig4_black_friday_vs_month_before.png")

# 5. daily heatmap
fig, ax = plt.subplots(figsize=(8.5, 3.2))
hs = ["lookfantastic", "notino", "tigota", "euronics", "toyscenter", "unieuro"]
mat = heat.loc[hs]
im = ax.imshow(mat.values, aspect="auto", cmap="Blues", vmin=0, vmax=65)
ax.set_yticks(range(len(hs)), [NAMES[s] for s in hs])
ax.set_xticks(range(mat.shape[1]), [f"{d.day} {d.strftime('%a')[:2]}" for d in mat.columns], fontsize=8)
for i in range(mat.shape[0]):
    for j in range(mat.shape[1]):
        v = mat.values[i, j]
        ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=7.5, color="white" if v > 35 else INK)
for d in (BF, CM):
    j = list(mat.columns).index(d)
    ax.add_patch(plt.Rectangle((j - 0.5, -0.5), 1, len(hs), fill=False, lw=1.8, ec=INK))
ax.grid(False)
ax.set_title("% of products cheaper than at any time 21 Oct to 19 Nov, by day (boxes: Black Friday, Cyber Monday)")
fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01)
save(fig, "fig5_daily_real_deals.png")

# 6. price index
fig, axes = plt.subplots(2, 3, figsize=(11, 5), sharex=True, sharey=True)
for ax, s in zip(axes.flat, ["toyscenter", "lookfantastic", "notino", "tigota", "euronics", "unieuro"], strict=False):
    t = idx[idx.shop == s].copy()
    t["local_date"] = pd.to_datetime(t.local_date)
    t = t.set_index("local_date").asfreq("D")
    ax.axvspan(pd.Timestamp(WIN[0]), pd.Timestamp(WIN[1]) + pd.Timedelta(days=1), color="#f4e7b8", lw=0)
    ax.axvline(pd.Timestamp(BF) + pd.Timedelta(hours=12), color=RED, lw=1)
    ax.plot(t.index, t["index"], color=INK, lw=1.6)
    ax.set_title(NAMES[s], fontsize=10)
    ax.set_ylim(70, 106)
for ax in axes[:, 0]:
    ax.set_ylabel("price index")
for ax in axes[-1]:
    ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(bymonthday=[1, 15]))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    ax.tick_params(axis="x", labelsize=8)
fig.suptitle("Median product price relative to its own 5 Oct to 15 Nov median (=100). Shaded: Black Week, red: Black Friday", x=0.01, ha="left", fontweight="bold", fontsize=11)
save(fig, "fig6_price_index.png")

# 7. one product
u = df[df.url.str.contains("mario-badescu/drying-lotion") & df.url.str.contains("p-16091911")]
g = u.groupby("local_date").agg(price=("price", "min"), prev=("displayed_prev_price", "max"), low=("displayed_low30_price", "min")).reset_index()
g["local_date"] = pd.to_datetime(g.local_date)
fig, ax = plt.subplots(figsize=(8, 3.4))
ax.axvspan(pd.Timestamp(BF) - pd.Timedelta(days=30), pd.Timestamp(BF), color="#eeeeea", lw=0, label="30 days before Black Friday")
ax.step(g.local_date, g.price, where="post", color=INK, lw=2, label="price (lowest of the day)")
ax.step(g.local_date, g.prev, where="post", color=ORANGE, lw=2, label="crossed-out price on the page")
ax.step(g.local_date, g.low, where="post", color=BLUE, lw=1.3, ls=(0, (2, 2)), label="'lowest price in 30 days' shown by the shop")
ax.axvline(pd.Timestamp(BF) + pd.Timedelta(hours=12), color=RED, lw=1)
ax.annotate("Black Friday: EUR 15.12, label -20%\nvs EUR 13.40 30-day low: +13%", xy=(pd.Timestamp(BF), 15.12), xytext=(pd.Timestamp("2026-10-16"), 19.5),
            fontsize=8.5, arrowprops=dict(arrowstyle="-", color=MUTED))
ax.set_ylabel("EUR")
ax.set_title("Example: Mario Badescu Drying Lotion, notino.it")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, fontsize=8)
ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
save(fig, "fig7_example_product.png")

# 8. collection coverage
fig, ax = plt.subplots(figsize=(10, 2.6))
order = ["euronics", "lookfantastic", "notino", "tigota", "toyscenter", "unieuro"]
for r, s in enumerate(order):
    for k, (_day, h, got, scheduled) in enumerate(runs[s]["grid"]):
        if not scheduled:
            continue
        ax.add_patch(plt.Rectangle((k // 2, r * 3 + h), 0.9, 0.9, color=INK if got else RED, lw=0))
ax.set_xlim(0, len(runs["euronics"]["grid"]) // 2)
ax.set_ylim(len(order) * 3, -0.5)
ax.set_yticks([r * 3 + 1 for r in range(len(order))], [f"{NAMES[s]} {runs[s]['collected']}/{runs[s]['expected']}" for s in order], fontsize=8.5)
days = [d for d, h, *_ in runs["euronics"]["grid"][::2]]
ax.set_xticks(range(0, len(days), 7), [pd.Timestamp(d).strftime("%d %b") for d in days[::7]], fontsize=8)
ax.grid(False)
ax.set_title("Collection runs: top row 08:00, bottom row 20:00 (black collected, red missed)")
save(fig, "fig8_collection_coverage.png")

OUT.write_text(json.dumps(R, indent=1, default=str, ensure_ascii=False))
print("->", OUT)
