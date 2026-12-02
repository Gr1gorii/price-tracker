-- Day by day through Black Week: share of purchasable products cheaper (by more than 1%) than at any
-- time in the month before, and share more expensive. One row per shop and day, plus an "all" row per day.
with compared as (
    select shop, day, vs_month_before
    from {{ ref('fct_daily_prices') }}
    where period = 'black week' and vs_month_before is not null
)

select
    coalesce(shop, 'all')                                          as shop,
    day,
    strftime(day, '%a')                                            as weekday,
    count(*)                                                       as products,
    round(100 * avg((vs_month_before = 'cheaper')::int), 1)        as pct_cheaper,
    round(100 * avg((vs_month_before = 'more expensive')::int), 1) as pct_more_expensive
from compared
group by grouping sets ((shop, day), (day))
