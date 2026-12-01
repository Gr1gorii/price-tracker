-- How did Black Week labels compare with each product's lowest price of the previous 30 days?
SELECT
    shop,
    count(*)                                                     AS labels,
    median(claimed_pct)                                          AS median_claimed_pct,
    median(real_pct)                                             AS median_real_pct,
    round(100 * avg(reference_above_low30::INT), 1)              AS pct_above_30day_low,
    round(100 * avg((real_pct <= 0.5)::INT), 1)                  AS pct_no_real_saving
FROM labels
GROUP BY shop
ORDER BY labels DESC;
