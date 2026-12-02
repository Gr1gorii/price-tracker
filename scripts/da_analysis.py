"""Data analysis: SQL on the raw collection, KPI tables, BI exports and docs/data-analysis.md.

Run from the repo root:  uv run python scripts/da_analysis.py
1. writes exports/label_episodes.csv (checked Black Week labels) and exports/daily_shop_kpis.csv
2. runs every sql/NN_*.sql file with DuckDB
3. fills scripts/templates/data-analysis.md and writes docs/data-analysis.md, plus two figures
"""
import re
from datetime import date
from pathlib import Path

import duckdb
import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from bfp import compliance  # noqa: E402
from bfp.config import ComplianceSettings, Paths  # noqa: E402

SQL, EXP, FIG = Path("sql"), Path("exports"), Path("docs/figures")
TEMPLATE, DOC = Path("scripts/templates/data-analysis.md"), Path("docs/data-analysis.md")
EXP.mkdir(exist_ok=True)
NAMES = {"notino": "Notino", "toyscenter": "Toys Center", "lookfantastic": "Lookfantastic",
         "tigota": "Tigotà", "unieuro": "Unieuro", "euronics": "Euronics"}

# 1. checked label episodes, the same method as docs/report.md
df = compliance.load_ok_observations(Paths())
obs = compliance.filter_dates(compliance.check(df, ComplianceSettings()), date(2026, 11, 20), date(2026, 12, 1))
eps = compliance.episodes(obs).reset_index()
eps = eps[eps.verdict != "insufficient_history"]
labels = pd.DataFrame({
    "episode_id": eps.episode_id, "shop": eps.shop, "category": eps.category, "title": eps.title, "url": eps.url,
    "start_date": pd.to_datetime(eps.episode_start).dt.date, "price": eps.price, "reference_price": eps.reference_used,
    "reference_source": eps.reference_source.map({"prev": "crossed-out price", "pct_implied": "list price from -N%"}),
    "claimed_pct": (eps.claimed_discount * 100).round(1), "true_low30": eps.true_low30,
    "real_pct": (eps.honest_discount * 100).round(1), "reference_above_low30": eps.flag_reference_above_low30,
    "price_bump": eps.flag_price_bump, "bump_date": pd.to_datetime(eps.bump_ts).dt.date.where(eps.flag_price_bump),
    "low30_shown": eps.displayed_low30_price, "history_days": eps.history_days,
})
labels.sort_values(["shop", "start_date", "title"]).to_csv(EXP / "label_episodes.csv", index=False)
print("exports/label_episodes.csv", len(labels))

con = duckdb.connect()
con.execute((SQL / "00_views.sql").read_text())

# 2. daily KPIs per shop for BI tools
con.execute("""
COPY (
    WITH base AS (
        SELECT url, median(price) AS usual FROM daily
        WHERE day BETWEEN DATE '2026-10-05' AND DATE '2026-11-15' GROUP BY url
    )
    SELECT d.shop, d.day,
           count(*)                                                              AS products,
           round(100 * avg(d.has_label::INT), 1)                                 AS pct_labelled,
           round(100 * median(d.price / b.usual), 1)                             AS price_index,
           round(100 * avg((d.price_in_stock < m.low_before * 0.99)::INT)
                 FILTER (WHERE d.day >= DATE '2026-11-20' AND m.low_before IS NOT NULL), 1) AS pct_cheaper_than_month_before
    FROM daily d LEFT JOIN base b USING (url) LEFT JOIN month_before m USING (url)
    GROUP BY d.shop, d.day ORDER BY d.shop, d.day
) TO 'exports/daily_shop_kpis.csv' (HEADER)
""")
print("exports/daily_shop_kpis.csv")


def md_table(t: pd.DataFrame) -> str:
    def cell(v):
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return ""
        if isinstance(v, pd.Timestamp):
            return v.strftime("%Y-%m-%d")
        if isinstance(v, float):
            return f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1000 else f"{v:,.0f}"
        if isinstance(v, int):
            return f"{v:,}"
        return str(v).replace("|", "/")
    cols = [str(c) for c in t.columns]
    num = [pd.api.types.is_numeric_dtype(t[c]) and not pd.api.types.is_bool_dtype(t[c]) for c in t.columns]
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---:" if n else "---" for n in num) + "|"]
    out += ["| " + " | ".join(cell(v) for v in row) + " |" for row in t.itertuples(index=False)]
    return "\n".join(out)


# 3. the queries
results = {"00_views": ((SQL / "00_views.sql").read_text().strip(), None)}
for f in sorted(SQL.glob("[0-9][0-9]_*.sql")):
    if f.name.startswith("00_"):
        continue
    t = con.execute(f.read_text()).df()
    for c in t.columns:
        if pd.api.types.is_datetime64_any_dtype(t[c]):
            t[c] = t[c].dt.strftime("%Y-%m-%d")
    if "shop" in t.columns:
        t["shop"] = t.shop.map(NAMES).fillna(t.shop)
    t = t.rename(columns={k: v for k, v in NAMES.items() if k in t.columns})
    results[f.stem] = (f.read_text().strip(), t)
    print(f"\n== {f.stem}\n{t.to_string(index=False, max_rows=40)}")

# figures
weekly = results["02_label_prevalence_weekly"][1].set_index("week")
fig, ax = plt.subplots(figsize=(8, 3.6))
for c, col in zip(weekly.columns, ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"], strict=False):
    ax.plot(pd.to_datetime(weekly.index) + pd.Timedelta(days=3), weekly[c], marker="o", ms=3.5, lw=1.8, color=col, label=c)
ax.axvspan(pd.Timestamp("2026-11-20"), pd.Timestamp("2026-12-02"), color="#f4e7b8", lw=0)
ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(bymonthday=[1, 15]))
ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
ax.set_ylabel("% of products with a label")
ax.set_title("Share of products wearing a discount label, weekly average (shaded: Black Week)", loc="left", fontweight="bold", fontsize=11)
ax.legend(ncol=6, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12))
ax.spines[["top", "right"]].set_visible(False)
ax.grid(color="#e3e3de")
fig.savefig(FIG / "da_label_prevalence.png", dpi=150, bbox_inches="tight")
plt.close(fig)

moves = results["06_price_moves_weekly"][1]
shops = list(NAMES.values())
fig, axes = plt.subplots(2, 3, figsize=(11, 4.6), sharex=True)
for ax, s in zip(axes.flat, shops, strict=False):
    t = moves[moves.shop == s]
    x = pd.to_datetime(t.week)
    ax.bar(x - pd.Timedelta(days=1.2), t.rises, width=2.4, color="#e34948", label="rises")
    ax.bar(x + pd.Timedelta(days=1.2), t.cuts, width=2.4, color="#2a78d6", label="cuts")
    ax.axvline(pd.Timestamp("2026-11-23"), color="#9a9a94", lw=0.8)
    ax.set_title(s, loc="left", fontsize=10, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e3e3de")
    ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(bymonthday=[1, 15]))
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    ax.tick_params(axis="x", labelsize=8)
axes[0, 0].legend(frameon=False, fontsize=8)
fig.suptitle("Price moves of more than 1% per week (red: rises, blue: cuts; grey line: Black Week)", x=0.01, ha="left", fontweight="bold", fontsize=11)
fig.tight_layout()
fig.savefig(FIG / "da_price_moves.png", dpi=150, bbox_inches="tight")
plt.close(fig)

# 4. the document
if TEMPLATE.exists():
    doc = TEMPLATE.read_text()
    doc = re.sub(r"<!-- sql:(\w+) -->", lambda m: f"```sql\n{results[m.group(1)][0]}\n```", doc)
    doc = re.sub(r"<!-- result:(\w+) -->", lambda m: md_table(results[m.group(1)][1]), doc)
    DOC.write_text(doc)
    print("->", DOC)
