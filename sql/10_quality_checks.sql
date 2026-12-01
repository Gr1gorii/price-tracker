-- Data quality checks on the raw collection: duplicates, impossible prices, unknown stock, labels without a reference.
WITH raw AS (
    SELECT * FROM read_parquet('data/observations/**/*.parquet', hive_partitioning = true, union_by_name = true)
    WHERE status = 'ok'
)
SELECT
    shop,
    count(*)                                                        AS ok_rows,
    count(*) - count(DISTINCT url || '|' || slot)                   AS duplicate_url_run_rows,
    count(*) FILTER (WHERE price IS NULL OR price <= 0)             AS missing_or_non_positive_price,
    round(100 * avg((availability IS NULL)::INT), 1)                AS pct_stock_unknown,
    round(100 * avg((availability = 'OutOfStock')::INT), 1)         AS pct_out_of_stock,
    count(*) FILTER (WHERE displayed_prev_price < price)            AS crossed_out_below_price,
    count(*) FILTER (WHERE displayed_low30_price > displayed_prev_price) AS low30_above_crossed_out
FROM raw
GROUP BY shop
ORDER BY ok_rows DESC;
