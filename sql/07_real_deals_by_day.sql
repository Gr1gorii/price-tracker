-- Day by day through Black Week: share of in-stock products cheaper than at any time in the month before.
SELECT
    d.day,
    strftime(d.day, '%a')                                               AS weekday,
    count(*)                                                            AS products,
    round(100 * avg((d.price_in_stock < m.low_before * 0.99)::INT), 1)  AS pct_cheaper,
    round(100 * avg((d.price_in_stock > m.low_before * 1.01)::INT), 1)  AS pct_more_expensive
FROM daily d
JOIN month_before m USING (url)
WHERE d.day BETWEEN DATE '2026-11-20' AND DATE '2026-12-01'
  AND d.price_in_stock IS NOT NULL AND m.low_before IS NOT NULL
GROUP BY d.day
ORDER BY d.day;
