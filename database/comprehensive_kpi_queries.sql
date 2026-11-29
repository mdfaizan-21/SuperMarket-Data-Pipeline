-- ============================================================================
-- MegaMart Comprehensive KPI Queries
-- Problem 5: Comparative Store Performance Dashboard
-- ============================================================================
-- Computes 7 KPIs for each store to enable cross-store comparison.
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ============================================================================
-- KPI 1: Total Revenue by Store
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    s.location,
    SUM(st.quantity_sold * st.unit_price) AS total_revenue
FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY total_revenue DESC;


-- ============================================================================
-- KPI 2: Average Transaction Value
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    ROUND(SUM(st.quantity_sold * st.unit_price) / COUNT(st.transaction_id), 2) AS avg_transaction_value,
    COUNT(st.transaction_id) AS total_transactions
FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY avg_transaction_value DESC;


-- ============================================================================
-- KPI 3: Number of Unique Products Sold
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    COUNT(DISTINCT st.product_id) AS unique_products_sold,
    COUNT(DISTINCT p.category)    AS unique_categories
FROM sales_transactions st
JOIN stores s   ON st.store_id = s.store_id
JOIN products p ON st.product_id = p.product_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY unique_products_sold DESC;


-- ============================================================================
-- KPI 4: Inventory Turnover Ratio
-- (Total Units Sold / Average Inventory on Hand)
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    SUM(st.quantity_sold)       AS total_units_sold,
    AVG(i.quantity_on_hand)     AS avg_inventory,
    ROUND(
        CAST(SUM(st.quantity_sold) AS FLOAT) /
        NULLIF(AVG(i.quantity_on_hand), 0),
        2
    ) AS inventory_turnover_ratio
FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
JOIN inventory i ON i.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY inventory_turnover_ratio DESC;


-- ============================================================================
-- KPI 5: Top 3 Categories by Sales per Store
-- ============================================================================

WITH category_sales AS (
    SELECT
        s.store_id,
        s.store_name,
        p.category,
        SUM(st.quantity_sold * st.unit_price) AS category_revenue,
        ROW_NUMBER() OVER (
            PARTITION BY s.store_id
            ORDER BY SUM(st.quantity_sold * st.unit_price) DESC
        ) AS category_rank
    FROM sales_transactions st
    JOIN stores s   ON st.store_id = s.store_id
    JOIN products p ON st.product_id = p.product_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY s.store_id, p.category
)
SELECT store_name, category_rank, category, category_revenue
FROM category_sales
WHERE category_rank <= 3
ORDER BY store_name, category_rank;


-- ============================================================================
-- KPI 6: Market Share (% of Total Chain Revenue)
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    SUM(st.quantity_sold * st.unit_price) AS store_revenue,
    ROUND(
        100.0 * SUM(st.quantity_sold * st.unit_price) /
        (SELECT SUM(st2.quantity_sold * st2.unit_price)
         FROM sales_transactions st2
         WHERE st2.sale_date BETWEEN '2024-01-01' AND '2024-12-31'),
        1
    ) AS market_share_pct
FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY market_share_pct DESC;


-- ============================================================================
-- KPI 7: Year-over-Month Trend (Monthly revenue with MoM change)
-- ============================================================================

WITH monthly AS (
    SELECT
        s.store_id,
        s.store_name,
        strftime('%Y-%m', st.sale_date) AS month,
        SUM(st.quantity_sold * st.unit_price) AS revenue
    FROM sales_transactions st
    JOIN stores s ON st.store_id = s.store_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY s.store_id, month
)
SELECT
    store_name,
    month,
    revenue,
    LAG(revenue) OVER (PARTITION BY store_id ORDER BY month) AS prev_month,
    ROUND(
        (revenue - LAG(revenue) OVER (PARTITION BY store_id ORDER BY month))
        * 100.0 / NULLIF(LAG(revenue) OVER (PARTITION BY store_id ORDER BY month), 0),
        1
    ) AS mom_change_pct
FROM monthly
ORDER BY store_name, month;


-- ============================================================================
-- COMBINED DASHBOARD VIEW: All KPIs in one query
-- ============================================================================

SELECT
    s.store_id,
    s.store_name,
    s.location,
    s.manager_name,

    -- KPI 1: Total Revenue
    SUM(st.quantity_sold * st.unit_price) AS total_revenue,

    -- KPI 2: Avg Transaction Value
    ROUND(SUM(st.quantity_sold * st.unit_price) / COUNT(st.transaction_id), 2) AS avg_txn_value,

    -- KPI 3: Unique Products Sold
    COUNT(DISTINCT st.product_id) AS unique_products,

    -- KPI 6: Market Share
    ROUND(
        100.0 * SUM(st.quantity_sold * st.unit_price) /
        (SELECT SUM(st2.quantity_sold * st2.unit_price)
         FROM sales_transactions st2
         WHERE st2.sale_date BETWEEN '2024-01-01' AND '2024-12-31'),
        1
    ) AS market_share_pct,

    -- Transactions & Units
    COUNT(st.transaction_id) AS total_transactions,
    SUM(st.quantity_sold) AS total_units_sold

FROM sales_transactions st
JOIN stores s ON st.store_id = s.store_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY s.store_id
ORDER BY total_revenue DESC;

-- ============================================================================
-- End of Comprehensive KPI Queries
-- ============================================================================
