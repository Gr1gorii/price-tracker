-- Shop dimension for BI tools.
{{ config(materialized='external', location='exports/bi/shops.csv', format='csv') }}

select * from {{ ref('dim_shops') }} order by shop
