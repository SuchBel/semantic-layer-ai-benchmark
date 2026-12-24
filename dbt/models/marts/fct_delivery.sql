-- One row per delivered order that has a delivery timestamp.
-- Several candidate timings are exposed side by side; the certified one is chosen in the semantic layer.
with shipped_late as (
    select o.order_id, bool_or(o.delivered_to_carrier_at > i.shipping_limit_at) as is_seller_shipped_late
    from {{ ref('stg_orders') }} as o
    join {{ ref('stg_order_items') }} as i using (order_id)
    group by 1
)
select
    o.order_id,
    cast(o.purchased_at as date) as order_date,
    c.state as customer_state,
    o.purchased_at,
    o.delivered_to_customer_at,
    o.estimated_delivery_date,
    date_diff('second', o.purchased_at, o.delivered_to_customer_at) / 86400.0 as days_from_purchase,
    date_diff('second', o.approved_at, o.delivered_to_customer_at) / 86400.0 as days_from_approval,
    date_diff('second', o.delivered_to_carrier_at, o.delivered_to_customer_at) / 86400.0 as days_from_carrier,
    cast(o.delivered_to_customer_at as date) > o.estimated_delivery_date as is_late_by_date,
    o.delivered_to_customer_at > cast(o.estimated_delivery_date as timestamp) as is_late_by_timestamp,
    s.is_seller_shipped_late
from {{ ref('stg_orders') }} as o
join {{ ref('stg_customers') }} as c using (customer_id)
left join shipped_late as s using (order_id)
where o.order_status = 'delivered' and o.delivered_to_customer_at is not null
