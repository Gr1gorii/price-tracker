-- How much data is there per shop?
SELECT
    shop,
    count(DISTINCT url)   AS product_urls,
    count(*)              AS observations,
    count(DISTINCT slot)  AS runs,
    min(day)              AS first_day,
    max(day)              AS last_day
FROM obs
GROUP BY shop
ORDER BY observations DESC;
