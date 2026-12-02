-- All shops together on Black Friday: products compared and share cheaper than the month before.
with report as (
    select content from {{ source('published', 'report_numbers') }}
)

select d.products, d.pct_cheaper
from {{ ref('real_deals_by_day') }} d
cross join report r
where d.shop = 'all'
  and d.day = date '{{ var("black_friday") }}'
  and (d.products <> json_extract(r.content, '$.shopper_view.black_friday.all.n')::bigint
       or {{ differs('d.pct_cheaper', "json_extract(r.content, '$.shopper_view.black_friday.all.cheaper')::double", 0.05) }})
