-- One row per uninterrupted run of a discount label on a product page, for survival analysis:
-- how long a label stays on. A run starts at the first reading that shows a discount and ends at
-- the first later reading without one (the event). A run still on at the product's last reading
-- is censored. A run already on at the product's first reading started before the collection
-- (left-truncated). A change of the crossed-out price does not end a run.
-- The gap columns describe the time without a label: from the end of this run to the start of the
-- product's next run (censored at the product's last reading).
with readings as (
    select
        *,
        sum(case when has_discount then 0 else 1 end)
            over (partition by url order by ts rows between unbounded preceding and current row) as run_id,
        min(ts) over (partition by url) as first_reading_ts,
        max(ts) over (partition by url) as last_reading_ts,
        lead(ts) over (partition by url order by ts)   as next_ts,
        lead(price) over (partition by url order by ts) as next_price
    from {{ ref('stg_observations') }}
),

runs as (
    select
        url,
        any_value(shop)                              as shop,
        any_value(category)                          as category,
        run_id,
        min(ts)                                      as start_ts,
        max(ts)                                      as last_ts,
        count(*)                                     as readings,
        arg_min(price, ts)                           as start_price,
        arg_min(prev_price, ts)                      as start_prev_price,
        arg_min(pct_shown, ts)                       as start_pct_shown,
        arg_max(price, ts)                           as last_price,
        arg_max(next_ts, ts)                         as end_ts,       -- first reading without a discount
        arg_max(next_price, ts)                      as price_after,
        min(ts) = any_value(first_reading_ts)        as left_truncated,
        any_value(last_reading_ts)                   as product_last_ts
    from readings
    where has_discount
    group by url, run_id
),

sequenced as (
    select
        *,
        lag(coalesce(end_ts, last_ts)) over (partition by url order by start_ts) as previous_stop_ts,
        lead(start_ts) over (partition by url order by start_ts)                 as next_start_ts
    from runs
),

first_episode as (
    -- the episode of the run's first reading, for the 30-day low before the run started
    select e.url, e.ts, w.true_low30, w.history_days
    from {{ ref('int_discount_episodes') }} e
    join {{ ref('int_episode_windows') }} w using (episode_id)
)

select
    left(sha1(r.url), 8) || ':' || strftime(timezone('Europe/Rome', r.start_ts), '%Y%m%dT%H%M') as run_key,
    left(sha1(r.url), 8)                                         as product_id,
    r.shop,
    r.category,
    r.start_ts,
    cast(timezone('Europe/Rome', r.start_ts) as date)           as start_date,
    coalesce(r.end_ts, r.last_ts)                                as stop_ts,
    (epoch(coalesce(r.end_ts, r.last_ts)) - epoch(r.start_ts)) / 86400.0 as duration_days,
    r.end_ts is not null                                         as ended,
    r.left_truncated,
    r.readings,
    r.start_price,
    case
        when r.start_pct_shown > 0         then r.start_pct_shown
        when r.start_prev_price is not null then round(100 * (1 - r.start_price / r.start_prev_price), 1)
    end                                                          as claimed_pct,
    r.start_prev_price is null                                   as list_price_based,
    f.true_low30,
    f.history_days,
    f.true_low30 is not null and f.history_days >= {{ var('min_history_days') }} as checkable,
    round(100 * (1 - r.start_price / f.true_low30), 1)           as real_pct,
    (1 - r.start_price / f.true_low30) <= 0.005                  as no_real_saving,
    cast(timezone('Europe/Rome', r.start_ts) as date)
        between date '{{ var("black_week_start") }}' and date '{{ var("black_week_end") }}' as started_in_black_week,
    r.last_price,
    r.price_after,
    round(100 * (r.price_after / r.last_price - 1), 1)            as price_change_after_pct,
    (epoch(r.start_ts) - epoch(r.previous_stop_ts)) / 86400.0     as days_since_previous_label,
    case when r.end_ts is not null
         then (epoch(coalesce(r.next_start_ts, r.product_last_ts)) - epoch(r.end_ts)) / 86400.0 end as gap_days,
    r.next_start_ts is not null                                  as label_returned
from sequenced r
left join first_episode f on f.url = r.url and f.ts = r.start_ts
