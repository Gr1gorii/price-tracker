-- One row per shop: the KPIs proposed in docs/business-analysis.md, on Black Friday (27 November).
with labels as (
    select
        shop,
        count(*)                                              as labels_checked,
        round(100 - 100 * avg(reference_above_low30::int), 1) as label_integrity_pct,
        median(real_pct)                                      as median_real_discount_pct,
        round(100 * avg(no_real_saving::int), 1)              as pct_labels_without_saving
    from {{ ref('fct_black_week_labels') }}
    group by shop
),

black_friday as (
    select
        shop,
        round(100 * avg(has_label::int), 1)                                       as pct_labelled,
        count(*) filter (where vs_month_before is not null)                        as products_compared,
        round(100 * avg((vs_month_before = 'cheaper')::int), 1)                    as real_deal_rate_pct,
        round(100 * avg((vs_month_before = 'more expensive')::int), 1)             as pct_more_expensive,
        round(100 * (sum(price_in_stock) filter (where vs_month_before is not null)
                     / sum(low_before) filter (where vs_month_before is not null) - 1), 1) as basket_change_pct
    from {{ ref('fct_daily_prices') }}
    where is_black_friday
    group by shop
)

select
    s.shop,
    s.shop_name,
    bf.pct_labelled                         as pct_labelled_on_black_friday,
    coalesce(l.labels_checked, 0)           as labels_checked,
    l.label_integrity_pct,
    l.median_real_discount_pct,
    l.pct_labels_without_saving,
    bf.products_compared,
    bf.real_deal_rate_pct,
    bf.pct_more_expensive,
    bf.basket_change_pct
from {{ ref('dim_shops') }} s
join black_friday bf using (shop)
left join labels l using (shop)
