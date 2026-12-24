select
    p.payment_key,
    p.order_id,
    p.payment_sequential,
    o.order_status,
    o.order_date,
    o.customer_state,
    p.payment_type,
    p.installments,
    p.payment_value
from {{ ref('stg_order_payments') }} as p
join {{ ref('fct_orders') }} as o using (order_id)
