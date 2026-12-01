-- By category: was the Black Friday price below the lowest price of the month before?
SELECT
    d.category,
    count(*)                                                         AS products,
    round(100 * avg((d.price_in_stock < m.low_before * 0.99)::INT), 1)  AS pct_cheaper,
    round(100 * avg((d.price_in_stock > m.low_before * 1.01)::INT), 1)  AS pct_more_expensive,
    round(100 * (sum(d.price_in_stock) / sum(m.low_before) - 1), 1)     AS basket_change_pct
FROM daily d
JOIN month_before m USING (url)
WHERE d.day = DATE '2026-11-27' AND d.price_in_stock IS NOT NULL AND m.low_before IS NOT NULL
GROUP BY d.category
ORDER BY pct_cheaper DESC;
