-- Daily KPIs per shop for BI tools.
{{ config(materialized='external', location='exports/bi/daily_shop_kpis.csv', format='csv') }}

select * from {{ ref('daily_shop_kpis') }} order by shop, day
