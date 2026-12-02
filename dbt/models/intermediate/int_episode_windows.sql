-- For every discount episode, the 30 days before it started (the law counts from the reduction):
-- days with data, the lowest purchasable price, and the largest rise above the running low inside
-- the window, as window_stats() in src/bfp/compliance.py.
with episodes as (
    select distinct shop, url, episode_id, episode_start
    from {{ ref('int_discount_episodes') }}
),

window_readings as (
    select
        e.episode_id,
        o.ts,
        o.local_date,
        o.price,
        o.purchasable
    from episodes e
    join {{ ref('stg_observations') }} o
      on o.url = e.url
     and o.ts >= e.episode_start - to_hours(24 * {{ var('window_days') }})
     and o.ts <  e.episode_start
),

history as (
    select episode_id, count(distinct local_date) as history_days
    from window_readings
    group by episode_id
),

purchasable as (
    select
        episode_id,
        ts,
        price,
        min(price) over (partition by episode_id order by ts rows between unbounded preceding and 1 preceding) as low_so_far
    from window_readings
    where purchasable
),

lows as (
    select
        episode_id,
        min(price)                         as true_low30,
        max(ts) filter (where price = low) as true_low30_ts
    from (select *, min(price) over (partition by episode_id) as low from purchasable)
    group by episode_id
),

bumps as (
    -- the reading with the largest ratio to the lowest price before it; ties go to the earliest reading
    select episode_id, price / low_so_far - 1 as bump_pct, ts as bump_ts
    from purchasable
    where low_so_far is not null
    qualify row_number() over (partition by episode_id order by price / low_so_far desc, ts) = 1
)

select
    e.shop,
    e.url,
    e.episode_id,
    e.episode_start,
    e.episode_start - to_hours(24 * {{ var('window_days') }}) as window_start,
    coalesce(h.history_days, 0)                         as history_days,
    l.true_low30,
    l.true_low30_ts,
    case when l.true_low30 is null then null else coalesce(b.bump_pct, 0) end as bump_pct,
    b.bump_ts
from episodes e
left join history h using (episode_id)
left join lows    l using (episode_id)
left join bumps   b using (episode_id)
