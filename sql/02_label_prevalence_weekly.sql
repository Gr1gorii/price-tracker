-- What share of products wore a discount label, week by week?
WITH weekly AS (
    SELECT shop, date_trunc('week', day) AS week, round(100 * avg(has_label::INT), 1) AS pct_labelled
    FROM daily
    WHERE day >= DATE '2026-10-05'
    GROUP BY shop, week
)
PIVOT weekly ON shop USING first(pct_labelled) ORDER BY week;
