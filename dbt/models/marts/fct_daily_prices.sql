-- One row per product and Rome day, compared with the month before Black Week.
-- low_before is the lowest purchasable price from 21 October to 19 November; a day price within 1%
-- of it counts as the same price. usual_price is the median price from 5 October to 15 November.
with daily as (
    select * from {{ ref('int_daily_prices') }}
),

month_before as (
    select url, min(price_in_stock) as low_before
    from daily
    where day between date '{{ var("baseline_start") }}' and date '{{ var("baseline_end") }}'
    group by url
),

usual as (
    select url, median(price) as usual_price
    from daily
    where day between date '{{ var("usual_price_start") }}' and date '{{ var("usual_price_end") }}'
    group by url
)

select
    left(sha1(d.url), 8)                                   as product_id,
    d.url,
    d.shop,
    d.category,
    d.day,
    case
        when d.day between date '{{ var("black_week_start") }}' and date '{{ var("black_week_end") }}' then 'black week'
        when d.day between date '{{ var("baseline_start") }}' and date '{{ var("baseline_end") }}'     then 'month before'
        else 'other'
    end                                                    as period,
    d.day = date '{{ var("black_friday") }}'               as is_black_friday,
    d.readings,
    d.price,
    d.price_in_stock,
    d.has_label,
    m.low_before,
    u.usual_price,
    round(100 * d.price / u.usual_price, 1)                as price_index,
    case
        when d.price_in_stock is null or m.low_before is null                   then null
        when d.price_in_stock < m.low_before * (1 - {{ var('same_price_band') }}) then 'cheaper'
        when d.price_in_stock > m.low_before * (1 + {{ var('same_price_band') }}) then 'more expensive'
        else 'same'
    end                                                    as vs_month_before
from daily d
left join month_before m using (url)
left join usual u using (url)
