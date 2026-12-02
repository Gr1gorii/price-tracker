-- One row per product URL.
select
    left(sha1(url), 8)                                as product_id,
    url,
    any_value(shop)                                   as shop,
    any_value(category)                               as category,
    arg_max(title, ts)                                as title,
    arg_max(ean, ts) filter (where ean is not null)   as ean,
    min(local_date)                                   as first_seen,
    max(local_date)                                   as last_seen,
    count(distinct local_date)                        as days_seen,
    count(*)                                          as readings,
    bool_or(has_discount)                             as ever_labelled,
    bool_or(low30_shown is not null)                  as shows_low30
from {{ ref('stg_observations') }}
group by url
