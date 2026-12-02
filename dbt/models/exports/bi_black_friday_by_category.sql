-- Black Friday by shop and category for BI tools.
{{ config(materialized='external', location='exports/bi/black_friday_by_category.csv', format='csv') }}

select * from {{ ref('black_friday_by_category') }} order by shop, category
