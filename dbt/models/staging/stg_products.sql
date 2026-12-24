-- English category name; keeps the Portuguese one where no translation exists.
select
    p.product_id,
    coalesce(t.product_category_name_english, p.product_category_name, 'unknown') as category
from {{ source('raw', 'products') }} as p
left join {{ source('raw', 'category_translation') }} as t using (product_category_name)
