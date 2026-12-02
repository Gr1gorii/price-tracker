-- One row per shop and day for dashboards: products seen, share labelled, median price index and,
-- from Black Week on, the share cheaper than the month before.
select
    shop,
    day,
    count(*)                                                         as products,
    round(100 * avg(has_label::int), 1)                              as pct_labelled,
    round(100 * median(price / usual_price), 1)                      as price_index,
    round(100 * avg((vs_month_before = 'cheaper')::int)
          filter (where period = 'black week' and low_before is not null), 1) as pct_cheaper_than_month_before
from {{ ref('fct_daily_prices') }}
group by shop, day
