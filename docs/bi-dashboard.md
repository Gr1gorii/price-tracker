# BI dashboard: specification and build guide

A dashboard for the people the [business analysis](business-analysis.md) names as users: a
consumer association analyst who wants to know which shops to look at, and a category manager who
wants to know how their shop's labels compare. It is built on the CSV files that the
[dbt project](analytics-engineering.md) writes to [`exports/bi/`](../exports/bi), so every number
on it has a tested definition behind it.

Published version: [Black Friday Price Audit, Italy 2026](https://public.tableau.com/app/profile/hryhorii.klymenko/viz/BlackFridayPriceAuditItaly2026/BlackFridayPriceAuditItaly2026) on Tableau
Public. It is built on `shop_scorecard.csv`, `real_deals_by_day.csv` and `labels.csv`, related on
the shop, and shows four charts: products cheaper on Black Friday than in the month before, labels
counted from a price not above the 30-day low, the daily share of cheaper products in Black Week,
and the announced against the real discount of every label. The other pages below remain a
specification.

## 1. Data model

A star schema: two dimensions and two facts, plus small reporting tables that are already
aggregated.

```mermaid
erDiagram
    shops ||--o{ products : "shop"
    products ||--o{ daily_prices : "product_id"
    products ||--o{ labels : "product_id"
    shops ||--o{ labels : "shop"
    shops {
        string shop PK
        string shop_name
        string sector
        int product_urls
        float pct_readings_with_low30
    }
    products {
        string product_id PK
        string shop FK
        string category
        string title
        float low_before "lowest in-stock price 21 Oct to 19 Nov"
        float usual_price "median price 5 Oct to 15 Nov"
    }
    daily_prices {
        string product_id FK
        date day
        float price
        float price_in_stock
        bool has_label
        string vs_month_before "cheaper, same, more expensive"
    }
    labels {
        string episode_id PK
        string product_id FK
        string shop FK
        float claimed_pct
        float real_pct
        bool reference_above_low30
        bool price_bump
        bool no_real_saving
    }
```

| File | Rows | Grain |
|---|---:|---|
| `shops.csv` | 6 | shop |
| `products.csv` | 2,620 | product URL |
| `daily_prices.csv` | 127,668 | product and Rome day |
| `labels.csv` | 882 | checked Black Week label |
| `shop_scorecard.csv` | 6 | shop, KPIs already computed |
| `daily_shop_kpis.csv` | 352 | shop and day |
| `real_deals_by_day.csv` | 84 | shop and Black Week day, plus `all` |
| `black_friday_by_category.csv` | 8 | shop and category |

Relationships: `daily_prices.product_id` to `products.product_id` (many to one),
`labels.product_id` to `products.product_id`, `products.shop` and `labels.shop` to `shops.shop`.
Filter direction from the dimensions to the facts.

## 2. Measures

The definitions are the ones in the dbt models; the dashboard must not invent its own.

| Measure | Definition | DAX (Power BI) | Tableau / Looker Studio |
|---|---|---|---|
| Labels checked | count of labels | `COUNTROWS(labels)` | `COUNT([episode_id])` |
| Label integrity % | share of labels whose implied previous price is not more than 1% above the 30-day low | `1 - DIVIDE(CALCULATE(COUNTROWS(labels), labels[reference_above_low30]), COUNTROWS(labels))` | `1 - SUM(INT([reference_above_low30])) / COUNT([episode_id])` |
| No real saving % | share of labels with a real discount of 0.5% or less | `DIVIDE(CALCULATE(COUNTROWS(labels), labels[no_real_saving]), COUNTROWS(labels))` | `SUM(INT([no_real_saving])) / COUNT([episode_id])` |
| Median announced % | | `MEDIAN(labels[claimed_pct])` | `MEDIAN([claimed_pct])` |
| Median real % | discount against the 30-day low | `MEDIAN(labels[real_pct])` | `MEDIAN([real_pct])` |
| Real deal rate % | share of compared products cheaper than at any time in the month before (by more than 1%) | `DIVIDE(CALCULATE(COUNTROWS(daily_prices), daily_prices[vs_month_before] = "cheaper"), CALCULATE(COUNTROWS(daily_prices), NOT ISBLANK(daily_prices[vs_month_before])))` | `SUM(IIF([vs_month_before] = "cheaper", 1, 0)) / SUM(IIF(ISNULL([vs_month_before]), 0, 1))` |
| More expensive % | same, more expensive by more than 1% | as above with `"more expensive"` | as above with `"more expensive"` |
| Basket change % | compared products at today's price against the same products at their month-before lows | `DIVIDE(SUMX(FILTER(daily_prices, NOT ISBLANK(daily_prices[vs_month_before])), daily_prices[price_in_stock]), SUMX(FILTER(daily_prices, NOT ISBLANK(daily_prices[vs_month_before])), RELATED(products[low_before]))) - 1` | `SUM(IIF(ISNULL([vs_month_before]), 0, [price_in_stock])) / SUM(IIF(ISNULL([vs_month_before]), 0, [low_before])) - 1` |
| Share labelled % | product-days with a label | `DIVIDE(CALCULATE(COUNTROWS(daily_prices), daily_prices[has_label]), COUNTROWS(daily_prices))` | `AVG(INT([has_label]))` |

The real deal rate, the share more expensive and the basket change only make sense for one day at
a time; the pages below always filter them to a day (Black Friday by default).

## 3. Pages

**1. Overview** (filter: day, default 27 November)

* Four tiles: labels checked, label integrity %, real deal rate %, basket change %.
* Bar chart, one bar per shop: real deal rate % and more expensive % side by side, sorted by real
  deal rate.
* Bar chart per shop: label integrity %. Euronics has no checked labels and shows as "no labels",
  not as zero.
* Line chart from `real_deals_by_day`: share cheaper than the month before, 20 November to
  1 December, one line per shop and a thicker line for `all`.

**2. Labels** (filters: shop, category, reference source)

* Scatter: announced % on x, real % on y, one dot per label, coloured by shop, with the diagonal
  (an honest label lies on it) and the zero line.
* Histogram of real % in 5-point bins.
* Table of the largest gaps (announced minus real) with title, price, reference price and 30-day low.
* Tile: share of labels that followed a price bump of 10% or more.

**3. Prices over time** (filters: shop, date range)

* Line chart from `daily_shop_kpis`: share of products wearing a label, per shop, with Black Week
  shaded.
* A second line chart: median price index (100 = usual price), per shop. Two charts, not one
  chart with two axes: the two measures have different scales.

**4. Product** (filter: one product, searchable by title)

* Daily price line for the product, with a horizontal reference line at `low_before` and the days
  with a label marked.
* Card with the product's labels from `labels.csv`: announced %, real %, flags.

Design rules: one colour per shop in a fixed order on every page; status colours (red, green)
only for "more expensive" and "cheaper"; no dual axes; every percentage labelled with its base
(for example "of 1,903 compared products").

## 4. Build

The files are small enough for the free tools.

**Tableau Public** (free; publishing makes the workbook public, which suits a portfolio)

1. Connect to a text file: `products.csv`, then add `daily_prices.csv`, `labels.csv` and
   `shops.csv` as related tables (relationships on `product_id` and `shop`, as in section 1).
2. Add `shop_scorecard.csv`, `daily_shop_kpis.csv` and `real_deals_by_day.csv` as separate data
   sources.
3. Create the calculated fields of section 2, then the sheets and dashboards of section 3.
4. Save to Tableau Public and put the link in the README.

**Power BI Desktop** (free; "publish to web" needs a work or school account)

1. Get data, Text/CSV, for every file; set `day`, `start_date`, `first_seen`, `last_seen` to Date.
2. Model view: relationships as in section 1, single direction from dimensions to facts.
3. Create the measures of section 2 in a `Measures` table.
4. Build the pages of section 3; export to PDF if it cannot be published.

**Looker Studio** (free with a Google account): upload each CSV as a file data source, blend
`daily_prices` with `products` on `product_id`, and use the Tableau formulas of section 2 (the
syntax is close: `CASE WHEN` instead of `IIF`).

## 5. Acceptance checks

Before the dashboard is shared, these values must match the [report](report.md):

| Where | Filter | Expected |
|---|---|---|
| Overview, real deal rate | 27 Nov, all shops | 14.6% of 1,903 compared products |
| Overview, more expensive | 27 Nov, all shops | 34.3% |
| Overview, basket change | 27 Nov, all shops | +3.0% |
| Overview, labels checked | all | 882 |
| Labels, no real saving | all | 47.7% |
| Labels, label integrity | Toys Center / Notino / Lookfantastic / Tigotà | 1.1% / 3.8% / 19.4% / 92.3% |
| Overview, real deal rate | 27 Nov, Lookfantastic | 60.5% of 243 |

The same numbers are tested in dbt (`tests/assert_scorecard_matches_report.sql`), so a mismatch
means the dashboard's measure, not the data, is wrong.
