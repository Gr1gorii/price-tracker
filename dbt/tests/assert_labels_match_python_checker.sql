-- The SQL models and the Python checker (src/bfp/compliance.py, exported by scripts/da_analysis.py)
-- must find the same Black Week labels with the same prices, 30-day lows, discounts and flags.
-- Returns every label on which they disagree.
with py as (
    select * from {{ source('python_checker', 'label_episodes') }}
),

dbt as (
    select * from {{ ref('fct_black_week_labels') }}
)

select
    coalesce(py.episode_id, dbt.episode_id) as episode_id,
    case
        when py.episode_id is null  then 'only in SQL'
        when dbt.episode_id is null then 'only in Python'
        else 'values differ'
    end as problem
from py
full outer join dbt on py.episode_id = dbt.episode_id
where py.episode_id is null
   or dbt.episode_id is null
   or {{ differs('py.price', 'dbt.price', 0.005) }}
   or {{ differs('py.reference_price', 'dbt.reference_price', 0.005) }}
   or {{ differs('py.true_low30', 'dbt.true_low30', 0.005) }}
   or {{ differs('py.low30_shown', 'dbt.low30_shown', 0.005) }}
   or {{ differs('py.claimed_pct', 'dbt.claimed_pct', 0.001) }}
   or {{ differs('py.real_pct', 'dbt.real_pct', 0.001) }}
   or py.history_days <> dbt.history_days
   or py.reference_above_low30 <> dbt.reference_above_low30
   or py.price_bump <> dbt.price_bump
   or py.start_date <> dbt.start_date
   or py.bump_date is distinct from dbt.bump_date
   or py.reference_source is distinct from dbt.reference_source
