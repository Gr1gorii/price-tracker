-- The shop scorecard must reproduce the numbers published in docs/report.md
-- (docs/report_numbers.json): Black Friday comparison with the month before, and the label checks.
-- Returns every shop and measure that differs by more than 0.05 points.
with report as (
    select content from {{ source('published', 'report_numbers') }}
),

pairs as (
    select
        s.shop,
        unnest([
            {'measure': 'products compared',  'published': json_extract(r.content, '$.shopper_view.black_friday.' || s.shop || '.n')::double,       'dbt': s.products_compared::double},
            {'measure': 'cheaper %',          'published': json_extract(r.content, '$.shopper_view.black_friday.' || s.shop || '.cheaper')::double, 'dbt': s.real_deal_rate_pct},
            {'measure': 'more expensive %',   'published': json_extract(r.content, '$.shopper_view.black_friday.' || s.shop || '.pricier')::double, 'dbt': s.pct_more_expensive},
            {'measure': 'basket change %',    'published': json_extract(r.content, '$.shopper_view.black_friday.' || s.shop || '.basket')::double,  'dbt': s.basket_change_pct},
            {'measure': 'labels',             'published': json_extract(r.content, '$.claims.' || s.shop || '.labels')::double,                     'dbt': s.labels_checked::double},
            {'measure': 'label integrity %',  'published': 100 - json_extract(r.content, '$.claims.' || s.shop || '.above_pct')::double,            'dbt': s.label_integrity_pct},
            {'measure': 'no real saving %',   'published': json_extract(r.content, '$.claims.' || s.shop || '.zero_pct')::double,                   'dbt': s.pct_labels_without_saving},
            {'measure': 'median real disc %', 'published': json_extract(r.content, '$.claims.' || s.shop || '.real_median')::double,                'dbt': s.median_real_discount_pct}
        ], recursive := true)
    from {{ ref('shop_scorecard') }} s
    cross join report r
)

select shop, measure, published, dbt
from pairs
where published is not null            -- Euronics has no checked labels in the report
  and {{ differs('published', 'dbt', 0.05) }}
