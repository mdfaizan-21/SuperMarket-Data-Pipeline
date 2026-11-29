-- ============================================================================
-- MegaMart Sales Performance Analysis
-- Problem 3: Sales Performance Analysis Queries
-- ============================================================================
-- These queries analyze sales trends across all 5 MegaMart stores,
-- identify best-selling products, and compare store performance.
-- ============================================================================

-- Enable foreign keys
PRAGMA foreign_keys = ON;

-- ============================================================================
-- Q1: Which store has the highest total revenue in 2024?
-- ============================================================================
-- Approach: JOIN sales with stores and products, calculate revenue as
-- SUM(quantity_sold * unit_price), group by store, order descending.
-- Using unit_price from sales_transactions (actual sale price).
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    s.location,
    SUM(st.quantity_sold * st.unit_price) AS total_revenue,
    COUNT(st.transaction_id)              AS total_transactions,
    SUM(st.quantity_sold)                 AS total_units_sold
FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY total_revenue DESC;


-- ============================================================================
-- Q2: What are the top 5 best-selling products by quantity?
-- ============================================================================
-- Approach: JOIN sales with products, aggregate total quantity sold,
-- rank by quantity descending.
-- ============================================================================

SELECT
    p.product_id,
    p.product_name,
    p.category,
    SUM(st.quantity_sold)                 AS total_quantity_sold,
    SUM(st.quantity_sold * st.unit_price) AS total_revenue,
    COUNT(DISTINCT st.store_id)           AS sold_in_stores
FROM sales_transactions st
JOIN products p ON st.product_id = p.product_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY p.product_id
ORDER BY total_quantity_sold DESC
LIMIT 5;


-- ============================================================================
-- Q3: How does each store rank by revenue and transaction count?
-- ============================================================================
-- Approach: Use window functions RANK() to rank stores on two dimensions.
-- ============================================================================

SELECT
    s.store_name,
    s.location,
    SUM(st.quantity_sold * st.unit_price)                                        AS total_revenue,
    COUNT(st.transaction_id)                                                     AS transaction_count,
    RANK() OVER (ORDER BY SUM(st.quantity_sold * st.unit_price) DESC)            AS revenue_rank,
    RANK() OVER (ORDER BY COUNT(st.transaction_id) DESC)                         AS transaction_rank,
    ROUND(SUM(st.quantity_sold * st.unit_price) / COUNT(st.transaction_id), 2)   AS avg_transaction_value
FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY revenue_rank;


-- ============================================================================
-- Q4: Which products are most profitable per store?
-- ============================================================================
-- Approach: Use ROW_NUMBER() window function partitioned by store to find
-- the top 3 products per store by revenue.
-- ============================================================================

WITH product_store_revenue AS (
    SELECT
        s.store_id,
        s.store_name,
        p.product_id,
        p.product_name,
        p.category,
        SUM(st.quantity_sold * st.unit_price) AS product_revenue,
        SUM(st.quantity_sold)                 AS units_sold,
        ROW_NUMBER() OVER (
            PARTITION BY s.store_id
            ORDER BY SUM(st.quantity_sold * st.unit_price) DESC
        ) AS rank_in_store
    FROM sales_transactions st
    JOIN stores s   ON st.store_id = s.store_id
    JOIN products p ON st.product_id = p.product_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY s.store_id, p.product_id
)
SELECT
    store_name,
    rank_in_store,
    product_name,
    category,
    product_revenue,
    units_sold
FROM product_store_revenue
WHERE rank_in_store <= 3
ORDER BY store_name, rank_in_store;


-- ============================================================================
-- Q5: What is the month-on-month sales trend for each store?
-- ============================================================================
-- Approach: Group by store and month, calculate monthly revenue,
-- use LAG() to compute month-over-month change.
-- ============================================================================

WITH monthly_sales AS (
    SELECT
        s.store_id,
        s.store_name,
        strftime('%Y-%m', st.sale_date)       AS sale_month,
        SUM(st.quantity_sold * st.unit_price)  AS monthly_revenue,
        COUNT(st.transaction_id)               AS monthly_transactions,
        SUM(st.quantity_sold)                  AS monthly_units
    FROM sales_transactions st
    JOIN stores s ON st.store_id = s.store_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY s.store_id, sale_month
)
SELECT
    store_name,
    sale_month,
    monthly_revenue,
    monthly_transactions,
    monthly_units,
    LAG(monthly_revenue) OVER (PARTITION BY store_id ORDER BY sale_month)  AS prev_month_revenue,
    ROUND(
        (monthly_revenue - LAG(monthly_revenue) OVER (PARTITION BY store_id ORDER BY sale_month))
        * 100.0
        / LAG(monthly_revenue) OVER (PARTITION BY store_id ORDER BY sale_month),
        1
    ) AS mom_growth_pct
FROM monthly_sales
ORDER BY store_name, sale_month;


-- ============================================================================
-- Q6: Which store has the most diverse product sales?
-- ============================================================================
-- Approach: Count distinct products and categories sold per store.
-- ============================================================================

SELECT
    s.store_name,
    s.location,
    COUNT(DISTINCT st.product_id)           AS unique_products_sold,
    COUNT(DISTINCT p.category)              AS unique_categories,
    COUNT(st.transaction_id)                AS total_transactions,
    SUM(st.quantity_sold * st.unit_price)    AS total_revenue
FROM sales_transactions st
JOIN stores s   ON st.store_id = s.store_id
JOIN products p ON st.product_id = p.product_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY unique_products_sold DESC, unique_categories DESC;


-- ============================================================================
-- End of Sales Analysis Queries
-- ============================================================================
