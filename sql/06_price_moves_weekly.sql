-- When did shops raise and cut prices? Day-to-day moves of more than 1% in the in-stock price.
WITH moves AS (
    SELECT
        shop, day, price_in_stock AS p,
        lag(price_in_stock) OVER (PARTITION BY url ORDER BY day) AS p_before,
        lag(day)            OVER (PARTITION BY url ORDER BY day) AS day_before
    FROM daily
    WHERE price_in_stock IS NOT NULL
)
SELECT
    shop,
    date_trunc('week', day)              AS week,
    sum((p > p_before * 1.01)::INT)      AS rises,
    sum((p < p_before * 0.99)::INT)      AS cuts
FROM moves
WHERE p_before IS NOT NULL AND day - day_before <= 2 AND day >= DATE '2026-10-05'
GROUP BY shop, week
ORDER BY shop, week;
