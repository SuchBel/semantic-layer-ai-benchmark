-- Fails (returns rows) if modeling dropped or duplicated orders or money.
with checks as (
    select 'orders' as check_name,
           (select count(*) from {{ source('raw', 'orders') }}) as expected,
           (select count(*) from {{ ref('fct_orders') }}) as actual
    union all
    select 'item price in orders',
           (select sum(cast(price as decimal(12, 2))) from {{ source('raw', 'order_items') }}),
           (select sum(item_price) from {{ ref('fct_orders') }})
    union all
    select 'item price in items',
           (select sum(cast(price as decimal(12, 2))) from {{ source('raw', 'order_items') }}),
           (select sum(price) from {{ ref('fct_order_items') }})
    union all
    select 'payment value in orders',
           (select sum(cast(payment_value as decimal(12, 2))) from {{ source('raw', 'order_payments') }}),
           (select sum(payment_value) from {{ ref('fct_orders') }})
    union all
    select 'payment value in payments',
           (select sum(cast(payment_value as decimal(12, 2))) from {{ source('raw', 'order_payments') }}),
           (select sum(payment_value) from {{ ref('fct_payments') }})
    union all
    select 'unique customers',
           (select count(distinct customer_unique_id) from {{ source('raw', 'customers') }}),
           (select count(*) from {{ ref('dim_customers') }})
)
select * from checks where expected is distinct from actual
