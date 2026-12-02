-- Checked Black Week labels for BI tools.
{{ config(materialized='external', location='exports/bi/labels.csv', format='csv') }}

select
    episode_id, product_id, shop, category, title, start_date, price,
    round(reference_price, 2) as reference_price, reference_source, claimed_pct,
    round(true_low30, 2) as true_low30, real_pct, reference_above_low30, price_bump, bump_date,
    low30_shown, no_real_saving
from {{ ref('fct_black_week_labels') }}
order by shop, start_date, episode_id
