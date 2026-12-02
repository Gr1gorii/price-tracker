-- Black Week deals by day for BI tools.
{{ config(materialized='external', location='exports/bi/real_deals_by_day.csv', format='csv') }}

select * from {{ ref('real_deals_by_day') }} order by shop, day
