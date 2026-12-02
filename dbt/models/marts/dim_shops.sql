-- One row per shop: names from the seed and what the collection saw.
with seen as (
    select
        shop,
        count(distinct url)                                  as product_urls,
        count(*)                                             as readings,
        count(distinct slot)                                 as runs,
        min(local_date)                                      as first_day,
        max(local_date)                                      as last_day,
        round(100 * avg((low30_shown is not null)::int), 1)  as pct_readings_with_low30,
        round(100 * avg((availability is null)::int), 1)     as pct_stock_unknown
    from {{ ref('stg_observations') }}
    group by shop
)

select
    s.shop,
    s.shop_name,
    s.domain,
    s.sector,
    seen.product_urls,
    seen.readings,
    seen.runs,
    seen.first_day,
    seen.last_day,
    seen.pct_readings_with_low30,
    seen.pct_stock_unknown
from {{ ref('shops') }} s
left join seen using (shop)
