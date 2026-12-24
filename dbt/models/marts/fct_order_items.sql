select
    i.order_item_key,
    i.order_id,
    i.order_item_id,
    o.order_status,
    o.order_date,
    o.customer_unique_id,
    o.customer_state,
    i.product_id,
    p.category,
    i.seller_id,
    s.state as seller_state,
    i.price,
    i.freight_value
from {{ ref('stg_order_items') }} as i
join {{ ref('fct_orders') }} as o using (order_id)
join {{ ref('stg_products') }} as p using (product_id)
join {{ ref('stg_sellers') }} as s using (seller_id)
