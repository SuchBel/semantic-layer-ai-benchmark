-- One row per order. Amounts are pre-aggregated so joins cannot multiply them.
-- No "revenue" column on purpose: choosing a definition is the semantic layer's job.
with items as (
    select order_id, count(*) as item_count, sum(price) as item_price, sum(freight_value) as freight_value
    from {{ ref('stg_order_items') }} group by 1
),
payments as (
    select order_id, sum(payment_value) as payment_value
    from {{ ref('stg_order_payments') }} group by 1
),
latest_review as (
    select order_id, review_score
    from {{ ref('stg_order_reviews') }}
    qualify row_number() over (partition by order_id order by answered_at desc, review_id) = 1
)
select
    o.order_id,
    o.customer_id,
    c.customer_unique_id,
    c.state as customer_state,
    c.city  as customer_city,
    o.order_status,
    o.purchased_at,
    cast(o.purchased_at as date) as order_date,
    coalesce(i.item_count, 0)    as item_count,
    coalesce(i.item_price, 0)    as item_price,
    coalesce(i.freight_value, 0) as freight_value,
    coalesce(p.payment_value, 0) as payment_value,
    r.review_score
from {{ ref('stg_orders') }} as o
join {{ ref('stg_customers') }} as c using (customer_id)
left join items as i using (order_id)
left join payments as p using (order_id)
left join latest_review as r using (order_id)
