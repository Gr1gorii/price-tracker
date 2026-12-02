-- One row per product and Rome day: lowest price, lowest purchasable price, label shown at least once.
select
    shop,
    url,
    category,
    any_value(title)                               as title,
    local_date                                     as day,
    count(*)                                       as readings,
    min(price)                                     as price,
    min(price) filter (where purchasable)          as price_in_stock,
    bool_or(has_discount)                          as has_label
from {{ ref('stg_observations') }}
group by shop, url, category, local_date
