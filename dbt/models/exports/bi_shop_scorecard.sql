-- Shop scorecard for BI tools.
{{ config(materialized='external', location='exports/bi/shop_scorecard.csv', format='csv') }}

select * from {{ ref('shop_scorecard') }} order by real_deal_rate_pct desc, shop
