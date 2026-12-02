-- Groups the readings that show a discount into episodes, as assign_episodes() in src/bfp/compliance.py:
-- a reading without a discount ends an episode, and so does a change of the crossed-out price by more
-- than the tolerance. Failed requests are not in stg_observations, so they never break an episode.
with readings as (
    select
        *,
        -- runs of consecutive discounted readings: the counter moves on every reading without a discount
        sum(case when has_discount then 0 else 1 end)
            over (partition by url order by ts rows between unbounded preceding and current row) as run_id
    from {{ ref('stg_observations') }}
),

discounted as (
    select
        *,
        last_value(prev_price ignore nulls)
            over (partition by url, run_id order by ts rows between unbounded preceding and 1 preceding) as last_prev_price,
        row_number() over (partition by url, run_id order by ts)                                      as position_in_run
    from readings
    where has_discount
),

marked as (
    select
        *,
        case
            when position_in_run = 1 then 1
            when prev_price is not null and last_prev_price is not null
                 and abs(prev_price - last_prev_price) > {{ var('episode_prev_tolerance') }} * last_prev_price then 1
            else 0
        end as starts_episode
    from discounted
),

numbered as (
    select
        *,
        sum(starts_episode) over (partition by url order by ts rows between unbounded preceding and current row) as episode_number
    from marked
)

select
    observation_id,
    shop,
    url,
    category,
    ean,
    title,
    slot,
    ts,
    local_date,
    price,
    prev_price,
    list_price,
    low30_shown,
    pct_shown,
    episode_number,
    min(ts) over (partition by url, episode_number) as episode_start,
    shop || ':' || left(sha1(url), 8) || ':'
        || strftime(timezone('Europe/Rome', min(ts) over (partition by url, episode_number)), '%Y%m%dT%H%M') as episode_id
from numbered
