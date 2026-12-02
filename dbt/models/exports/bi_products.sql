-- Product dimension for BI tools, with the two product-level reference prices. The URL is left out
-- to keep the file small (it is in dim_products).
{{ config(materialized='external', location='exports/bi/products.csv', format='csv') }}

with reference_prices as (
    select distinct product_id, low_before, usual_price
    from {{ ref('fct_daily_prices') }}
)

select
    p.product_id, p.shop, p.category, p.title, p.ean, p.first_seen, p.last_seen, p.days_seen,
    p.ever_labelled, p.shows_low30, r.low_before, round(r.usual_price, 2) as usual_price
from {{ ref('dim_products') }} p
left join reference_prices r using (product_id)
order by p.shop, p.product_id
