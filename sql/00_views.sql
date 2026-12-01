-- Base views over the raw collection. Run by scripts/da_analysis.py with DuckDB.
-- One row per successful price observation; day is the Rome date of the moment the price was read.
CREATE OR REPLACE VIEW obs AS
SELECT
    shop, url, category, title, slot,
    CAST(timezone('Europe/Rome', ts) AS DATE)            AS day,
    price,
    displayed_prev_price                                 AS prev_price,
    displayed_rrp_price                                  AS list_price,
    displayed_low30_price                                AS low30_shown,
    displayed_discount_pct                               AS pct_shown,
    (coalesce(displayed_prev_price - price > 0.005, false)
        OR coalesce(displayed_discount_pct, 0) > 0)      AS has_label,
    availability IS DISTINCT FROM 'OutOfStock'           AS in_stock
FROM read_parquet('data/observations/**/*.parquet', hive_partitioning = true, union_by_name = true)
WHERE status = 'ok' AND price IS NOT NULL;

-- One row per product and day: lowest price of the day, lowest in-stock price, label shown at least once.
CREATE OR REPLACE VIEW daily AS
SELECT
    shop, url, category, any_value(title)                AS title, day,
    min(price)                                           AS price,
    min(price) FILTER (WHERE in_stock)                   AS price_in_stock,
    bool_or(has_label)                                   AS has_label
FROM obs
GROUP BY shop, url, category, day;

-- Lowest in-stock price of the month before Black Week (21 Oct to 19 Nov).
CREATE OR REPLACE VIEW month_before AS
SELECT url, min(price_in_stock) AS low_before
FROM daily
WHERE day BETWEEN DATE '2026-10-21' AND DATE '2026-11-19'
GROUP BY url;

-- Checked Black Week label episodes (written by scripts/da_analysis.py from the compliance checker).
CREATE OR REPLACE VIEW labels AS
SELECT * FROM read_csv('exports/label_episodes.csv', header = true);
