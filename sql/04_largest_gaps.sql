-- Which labels promised the most compared with what they gave?
SELECT
    shop,
    left(title, 48)                       AS product,
    start_date,
    price,
    reference_price,
    true_low30,
    claimed_pct,
    real_pct,
    round(claimed_pct - real_pct, 1)      AS gap_points
FROM labels
ORDER BY gap_points DESC
LIMIT 10;
