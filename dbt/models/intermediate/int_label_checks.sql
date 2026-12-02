-- Every reading that showed a discount, checked against the lowest price of the 30 days before its
-- episode started. Columns and flags follow check() in src/bfp/compliance.py.
with readings as (
    select
        d.*,
        w.window_start,
        w.history_days,
        w.true_low30,
        w.true_low30_ts,
        w.bump_pct,
        w.bump_ts,
        case
            when d.pct_shown > 0       then d.pct_shown / 100
            when d.prev_price is not null then 1 - d.price / d.prev_price
        end as claimed_discount,
        case
            when d.prev_price is not null                 then d.prev_price
            when d.pct_shown > 0 and d.pct_shown < 100    then d.price / (1 - d.pct_shown / 100)
        end as reference_price,
        case
            when d.prev_price is not null                 then 'crossed-out price'
            when d.pct_shown > 0 and d.pct_shown < 100    then 'list price from -N%'
        end as reference_source
    from {{ ref('int_discount_episodes') }} d
    join {{ ref('int_episode_windows') }} w using (episode_id)
),

flagged as (
    select
        *,
        1 - price / true_low30 as real_discount,
        coalesce(reference_price > true_low30 * (1 + {{ var('reference_tolerance') }}), false) as flag_reference_above_low30,
        coalesce(bump_pct >= {{ var('bump_threshold') }}, false)                             as flag_price_bump,
        coalesce(low30_shown > true_low30 * (1 + {{ var('reference_tolerance') }}), false)    as flag_displayed_low30_above_true,
        -- the shop's own "30-day lowest" is below the price it calls discounted: needs no history
        coalesce(low30_shown < price * (1 - {{ var('reference_tolerance') }}), false)         as flag_self_reported_low30_below_price,
        true_low30 is not null and history_days >= {{ var('min_history_days') }}             as sufficient_history
    from readings
)

select
    *,
    claimed_discount - real_discount as discount_gap,
    flag_reference_above_low30 or flag_price_bump
        or flag_displayed_low30_above_true or flag_self_reported_low30_below_price as flagged,
    case
        when not sufficient_history then 'insufficient_history'
        when flag_reference_above_low30 or flag_price_bump
             or flag_displayed_low30_above_true or flag_self_reported_low30_below_price then 'flagged'
        else 'ok'
    end as verdict
from flagged
