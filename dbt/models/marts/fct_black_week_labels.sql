-- One row per discount label seen during Black Week (20 Nov to 1 Dec) with enough price history
-- to check it: the reading with the largest announced discount, the lowest price of the 30 days
-- before the label started, and the flags seen at any reading of the label in that period.
-- Same rows as exports/label_episodes.csv from the Python checker (tested in tests/).
with in_period as (
    select *
    from {{ ref('int_label_checks') }}
    where local_date between date '{{ var("black_week_start") }}' and date '{{ var("black_week_end") }}'
),

episode_flags as (
    select
        episode_id,
        count(*)                                     as readings,
        bool_or(flag_reference_above_low30)          as reference_above_low30,
        bool_or(flag_price_bump)                     as price_bump,
        bool_or(flag_displayed_low30_above_true)     as displayed_low30_above_true,
        bool_or(flag_self_reported_low30_below_price) as self_reported_low30_below_price
    from in_period
    group by episode_id
),

headline as (
    select *
    from in_period
    qualify row_number() over (partition by episode_id order by coalesce(claimed_discount, -1) desc, ts) = 1
)

select
    h.episode_id,
    left(sha1(h.url), 8)                             as product_id,
    h.shop,
    h.category,
    h.title,
    h.url,
    cast(timezone('UTC', h.episode_start) as date) as start_date,      -- UTC date, as in the Python export
    h.price,
    h.reference_price,
    h.reference_source,
    round_even(100 * h.claimed_discount, 1)          as claimed_pct,    -- half to even, as pandas
    h.true_low30,
    round_even(100 * h.real_discount, 1)             as real_pct,
    f.reference_above_low30,
    f.price_bump,
    case when f.price_bump then cast(timezone('UTC', h.bump_ts) as date) end as bump_date,
    h.low30_shown,
    h.history_days,
    f.readings,
    f.displayed_low30_above_true,
    f.self_reported_low30_below_price,
    h.real_discount <= 0.005                         as no_real_saving
from headline h
join episode_flags f using (episode_id)
where h.sufficient_history
