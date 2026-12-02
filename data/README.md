# Data card: Italian online prices, October to December 2026

Raw data behind the [report](../docs/report.md): every price the collector read, plus a health
record of every run.

| | |
|---|---|
| Period | 2 October to 1 December 2026 (Rome time), two scheduled runs a day at 08:00 and 20:00 |
| Shops | Euronics, Lookfantastic, Notino, Tigotà, Toys Center, Unieuro |
| Products | 2,205 (2,620 product URLs: some Notino products moved to variant URLs in mid-October) |
| Rows | 247,604 successful observations; 255,278 requests in total |
| Runs | 296 health records; 681 of 714 scheduled shop runs collected |
| Size | about 32 MB of Parquet |

## Layout

```
data/observations/date=YYYY-MM-DD/<HH>__<runner>__<shop>.parquet   one row per product and run
data/health/<slot>__<runner>.json                                   one record per run: counts by status, timing, robots.txt state
data/state/blocked.json                                             shops paused after block signals (empty at the end)
```

A slot ending in `m` (for example `2026-10-02T1411m`) is a manual run, not a scheduled one.

## Reading it

```python
import duckdb
duckdb.sql("""
    SELECT shop, count(*) AS rows, count(DISTINCT url) AS urls
    FROM read_parquet('data/observations/**/*.parquet', hive_partitioning = true, union_by_name = true)
    WHERE status = 'ok'
    GROUP BY shop
""")
```

Ready-made views are in [`sql/00_views.sql`](../sql/00_views.sql); the column list is in the
main [README](../README.md#data).

## Known issues

* **Stock status**: Unieuro publishes none and Tigotà never marks a product out of stock; unknown
  stock is treated as in stock.
* **Delisted products**: Toys Center and Tigotà removed some products during the study; their
  later runs return `not_found`.
* **Gaps**: Toys Center refused requests for about a week in October and the collector backed off;
  a few morning runs were missed for every shop (figure 8 of the report).
* **Displayed fields** are what the page showed, without correction. 137 Notino rows show a
  "lowest price in 30 days" above the crossed-out price.
* **Product selection** was made in early October from sitemaps and category pages; it is not a
  random sample of each catalogue.

## Collection rules

robots.txt respected (including wildcard rules), at least 5 seconds between requests to one shop,
an identified user agent, no logins, no CAPTCHA solving. Only product fields are stored: no
personal data, no reviews. Failed-parse HTML is sanitised and never committed.

## Use

Prices and availability are facts published by the shops; product titles and URLs belong to them.
The data is shared so that every number in the report can be reproduced and checked. It is a
measurement of public prices and says nothing about the legality of any shop's practices.
