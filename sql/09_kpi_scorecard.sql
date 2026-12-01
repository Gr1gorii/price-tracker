-- One row per shop: the KPIs proposed in docs/business-analysis.md.
WITH lab AS (
    SELECT shop, count(*) AS labels,
           round(100 - 100 * avg(reference_above_low30::INT), 1) AS label_integrity_pct,
           median(real_pct) AS median_real_discount_pct
    FROM labels GROUP BY shop
), deals AS (
    SELECT d.shop, count(*) AS products_in_stock,
           round(100 * avg((d.price_in_stock < m.low_before * 0.99)::INT), 1) AS real_deal_rate_pct,
           round(100 * (sum(d.price_in_stock) / sum(m.low_before) - 1), 1)    AS basket_change_pct
    FROM daily d JOIN month_before m USING (url)
    WHERE d.day = DATE '2026-11-27' AND d.price_in_stock IS NOT NULL AND m.low_before IS NOT NULL
    GROUP BY d.shop
), lab_share AS (
    SELECT shop, round(100 * avg(has_label::INT), 1) AS pct_labelled_on_black_friday
    FROM daily WHERE day = DATE '2026-11-27' GROUP BY shop
)
SELECT
    deals.shop,
    lab_share.pct_labelled_on_black_friday,
    coalesce(lab.labels, 0)          AS labels_checked,
    lab.label_integrity_pct,
    lab.median_real_discount_pct,
    deals.real_deal_rate_pct,
    deals.basket_change_pct
FROM deals
LEFT JOIN lab USING (shop)
LEFT JOIN lab_share USING (shop)
ORDER BY deals.real_deal_rate_pct DESC;
