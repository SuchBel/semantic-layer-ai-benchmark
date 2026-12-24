-- One row per real customer (customer_unique_id). Location comes from the latest order.
select
    customer_unique_id,
    arg_max(customer_state, purchased_at) as latest_state,
    arg_max(customer_city, purchased_at)  as latest_city,
    min(order_date) as first_order_date,
    max(order_date) as latest_order_date,
    count(*)        as order_count
from {{ ref('fct_orders') }}
group by 1
