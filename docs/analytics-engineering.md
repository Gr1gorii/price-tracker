# Analytics engineering: the dbt project

The [report](report.md) and the [data analysis](data-analysis.md) were first written as Python
scripts and a folder of SQL files. This document describes the [`dbt/`](../dbt) project that turns
them into tested, documented models: one place where "a discount label", "the 30-day low" and
"cheaper than the month before" are defined, checked on every push, and exported for BI tools.

```bash
make dbt         # uv run --group dbt dbt build --project-dir dbt --profiles-dir dbt   (about 5 s)
make dbt-docs    # static documentation with the lineage graph: dbt/target/static_index.html
```

Stack: dbt Core 1.12 with the DuckDB adapter, reading the Parquet files in `data/observations`
directly. No warehouse or account is needed. The generated documentation, with the lineage graph
and every model's columns and tests, is published at
[gr1gorii.github.io/price-tracker/dbt](https://gr1gorii.github.io/price-tracker/dbt/).

## 1. Lineage

```mermaid
flowchart LR
    raw[(data/observations<br>Parquet)] --> stg[stg_observations]
    seed[(seed: shops)] --> dim_shops
    stg --> daily[int_daily_prices]
    stg --> ep[int_discount_episodes]
    ep --> win[int_episode_windows]
    stg --> win
    ep --> chk[int_label_checks]
    win --> chk
    chk --> labels[fct_black_week_labels]
    daily --> fdp[fct_daily_prices]
    stg --> dim_products
    stg --> dim_shops
    fdp --> rep[shop_scorecard<br>real_deals_by_day<br>black_friday_by_category<br>daily_shop_kpis]
    labels --> rep
    rep --> bi[exports/bi/*.csv]
    labels --> bi
    fdp --> bi
    labels -. exposure .-> ml[classifier]
    rep -. exposure .-> report[report.md]
    bi -. exposure .-> dash[dashboard]
```

## 2. Layers

| Layer | Models | Grain | Materialized |
|---|---|---|---|
| Staging | `stg_observations` | one successful reading of a product page | view |
| Intermediate | `int_daily_prices` | product and Rome day | table |
| | `int_discount_episodes` | reading that showed a discount, with its episode | table |
| | `int_episode_windows` | discount episode, with the 30 days before it | table |
| | `int_label_checks` | reading that showed a discount, with its real discount and flags | table |
| Marts | `dim_shops`, `dim_products` | shop, product | table |
| | `fct_daily_prices` | product and Rome day, compared with the month before | table |
| | `fct_black_week_labels` | checked Black Week label (contract enforced) | table |
| Reporting | `shop_scorecard`, `real_deals_by_day`, `black_friday_by_category`, `daily_shop_kpis` | shop, day, category | table |
| Exports | `bi_*` | the marts as CSV in `exports/bi/` | external |

Every threshold is a project variable in [`dbt_project.yml`](../dbt/dbt_project.yml), with the
same values as `config/settings.yaml`: the 30-day window, 25 days of history, the 1% tolerances,
the 10% price bump, and the study periods. A run with other values (for example
`--vars '{"same_price_band": 0.02}'`) rebuilds every model with the new definition.

## 3. The Python checker, rewritten in SQL

The label check in `src/bfp/compliance.py` is a Python loop: for every product it walks through
the readings, opens an episode when a discount appears, closes it when the discount disappears or
the crossed-out price changes, and measures each episode against the 30 days before it. In SQL
the same logic is a gaps-and-islands problem:

1. **Runs of discounted readings**: a running count of readings without a discount gives every
   uninterrupted run its own number.
2. **Episodes**: inside a run, `last_value(prev_price ignore nulls)` over the earlier readings
   gives the crossed-out price in force; a change of more than 1% starts a new episode, and a
   running sum of episode starts numbers them.
3. **Window**: each episode joins the readings of the 30 days before it. The lowest purchasable
   price is the 30-day low; the largest ratio of a price to the lowest price before it, with
   `min() over (... rows between unbounded preceding and 1 preceding)`, is the price bump.
4. **Label**: the reading with the largest announced discount represents the label; the flags
   are `bool_or` over all its readings in Black Week.

The singular test [`assert_labels_match_python_checker`](../dbt/tests/assert_labels_match_python_checker.sql)
compares the result with the Python output on every label and every field: the same 882 labels,
the same prices, references, 30-day lows, announced and real discounts, history days, flags and
dates. Getting there exposed three differences that a code review would easily miss:

| Difference | Effect | Fix |
|---|---|---|
| `timestamptz - interval 30 days` in DuckDB is calendar arithmetic in the session time zone; pandas `Timedelta(days=30)` is exactly 720 hours | the clocks went back on 25 October, so windows that crossed it were one hour longer and 149 labels had a different number of history days | subtract `to_hours(24 * 30)` |
| casting a timestamp to a date uses the session time zone, which is Europe/Rome on a laptop and UTC in CI | the same code gives different dates on different machines | every date is converted explicitly (`timezone('Europe/Rome', ts)`), and CI runs with `TZ=UTC` |
| pandas rounds half to even, DuckDB `round()` half away from zero | 6.25% became 6.2% in Python and 6.3% in SQL for two labels | `round_even()` |

## 4. Tests

| Kind | Count | Examples |
|---|---:|---|
| Generic data tests | 63 | `unique`, `not_null`, `accepted_values`, `relationships` from facts to dimensions, and three custom ones: `positive`, `between`, `unique_combination` |
| Singular tests | 3 | the SQL labels equal the Python labels; the scorecard and the Black Friday total equal `docs/report_numbers.json` |
| Unit tests | 5 | discount detection and deduplication of repeated runs; an episode ends at a reading without a discount; a new crossed-out price starts an episode but a 0.5% change does not; the window low ignores out-of-stock prices and finds the bump |
| Model contract | 1 | `fct_black_week_labels`: column names and types are enforced, because the classifier and the report read it |

The tests were checked in the other direction too: building with a different price band and bump
threshold makes all three singular tests fail.

## 5. Exports for BI tools

`dbt build` writes the marts to [`exports/bi/`](../exports/bi) as CSV: a star schema
(`products`, `shops`, `daily_prices`, `labels`) and the reporting tables. The files are committed,
and CI fails if a model change would alter them without the new files being committed. How a
dashboard is built on them is in [bi-dashboard.md](bi-dashboard.md).

## 6. CI

[`.github/workflows/dbt.yml`](../.github/workflows/dbt.yml) runs when the models, the data or the
published numbers change:

1. `dbt parse`;
2. `dbt build`: models, unit tests, data tests, contract and the parity tests, in UTC;
3. `git diff --exit-code exports/bi`: the committed exports match the models;
4. `dbt docs generate --static`, uploaded as an artifact. The `pages` workflow builds the same
   documentation and publishes it with the project website.

## 7. What dbt does not replace

The statistics (bootstrap intervals, sign tests, the panel estimate) and the figures stay in
Python. They are analyses of the marts, not definitions; SQL is the right place for the
definitions and the tests, Python for the inference.
