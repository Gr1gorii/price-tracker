-- Labels that followed a price rise: in which week did the rise happen?
SELECT
    shop,
    date_trunc('week', CAST(bump_date AS DATE))   AS week_of_rise,
    count(*)                                      AS labels
FROM labels
WHERE price_bump
GROUP BY shop, week_of_rise
ORDER BY shop, week_of_rise;
