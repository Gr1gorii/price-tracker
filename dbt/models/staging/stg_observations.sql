-- One row per successful reading of a product page: the latest one if a run read the page twice.
-- local_date is the Rome date; purchasable and has_discount follow src/bfp/compliance.py.
with source as (
    select * from {{ source('collector', 'observations') }}
    where status = 'ok' and price is not null
),

deduplicated as (
    select
        *,
        row_number() over (partition by url, slot order by ts desc) as reading_rank
    from source
)

select
    md5(url || '|' || slot)                                   as observation_id,
    shop,
    url,
    category,
    ean,
    title,
    slot,
    ends_with(slot, 'm')                                      as manual_run,
    ts,
    cast(timezone('Europe/Rome', ts) as date)                 as local_date,
    cast(price as double)                                     as price,
    cast(displayed_prev_price as double)                      as prev_price,
    cast(displayed_rrp_price as double)                       as list_price,
    cast(displayed_low30_price as double)                     as low30_shown,
    cast(displayed_discount_pct as double)                    as pct_shown,
    availability,
    coalesce(availability not in ('OutOfStock', 'SoldOut', 'Discontinued'), true) as purchasable,
    coalesce(price < displayed_prev_price - 0.005, false)
        or coalesce(displayed_discount_pct > 0, false)        as has_discount
from deduplicated
where reading_rank = 1
