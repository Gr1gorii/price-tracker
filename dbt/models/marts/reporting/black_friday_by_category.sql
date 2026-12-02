-- By shop and category: was the Black Friday price below the lowest price of the month before?
select
    shop,
    category,
    count(*)                                                       as products,
    round(100 * avg((vs_month_before = 'cheaper')::int), 1)        as pct_cheaper,
    round(100 * avg((vs_month_before = 'more expensive')::int), 1) as pct_more_expensive,
    round(100 * (sum(price_in_stock) / sum(low_before) - 1), 1)    as basket_change_pct
from {{ ref('fct_daily_prices') }}
where is_black_friday and vs_month_before is not null
group by shop, category
