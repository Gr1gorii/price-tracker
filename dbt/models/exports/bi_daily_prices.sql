-- Product-day fact for BI tools, joined to products.csv on product_id. Periods, the price index and
-- the month-before low follow from the day and the product, so they are not repeated here.
{{ config(materialized='external', location='exports/bi/daily_prices.csv', format='csv') }}

select product_id, day, price, price_in_stock, has_label, vs_month_before
from {{ ref('fct_daily_prices') }}
order by product_id, day
