-- ============================================================================
-- MegaMart Inventory Optimization Analysis
-- Problem 4: Inventory Optimization Queries
-- ============================================================================
-- Analyzes inventory levels, sales velocity, and supplier performance
-- to generate actionable reorder recommendations.
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ============================================================================
-- Q1: Which products are currently out of stock or low stock (< 50 units)?
-- ============================================================================

SELECT
    s.store_name,
    s.location,
    p.product_name,
    p.category,
    i.quantity_on_hand,
    CASE
        WHEN i.quantity_on_hand = 0 THEN 'OUT OF STOCK'
        WHEN i.quantity_on_hand < 20 THEN 'CRITICAL'
        WHEN i.quantity_on_hand < 50 THEN 'LOW'
    END AS stock_status
FROM inventory i
JOIN stores s   ON i.store_id = s.store_id
JOIN products p ON i.product_id = p.product_id
WHERE i.quantity_on_hand < 50
ORDER BY i.quantity_on_hand ASC, s.store_name;


-- ============================================================================
-- Q2: Which products have the highest sales velocity (fastest moving)?
-- ============================================================================
-- Sales velocity = average units sold per day over the data period.
-- Active days = number of distinct days with at least one sale.
-- ============================================================================

SELECT
    p.product_id,
    p.product_name,
    p.category,
    SUM(st.quantity_sold)                       AS total_units_sold,
    COUNT(DISTINCT st.sale_date)                AS active_sale_days,
    ROUND(
        CAST(SUM(st.quantity_sold) AS FLOAT) /
        NULLIF(COUNT(DISTINCT st.sale_date), 0),
        2
    )                                           AS units_per_active_day,
    ROUND(
        CAST(SUM(st.quantity_sold) AS FLOAT) / 365.0,
        2
    )                                           AS avg_daily_velocity
FROM sales_transactions st
JOIN products p ON st.product_id = p.product_id
WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
GROUP BY p.product_id
ORDER BY avg_daily_velocity DESC;


-- ============================================================================
-- Q3: Which products are slow-moving and overstock candidates?
-- ============================================================================
-- Slow-moving: low total sales but high current inventory.
-- Overstocked: quantity_on_hand > 300 AND total_sold < median.
-- ============================================================================

SELECT
    s.store_name,
    p.product_name,
    p.category,
    i.quantity_on_hand,
    COALESCE(sales.total_sold, 0) AS total_sold,
    CASE
        WHEN COALESCE(sales.total_sold, 0) = 0 THEN 'NO SALES'
        ELSE ROUND(
            CAST(i.quantity_on_hand AS FLOAT) /
            (CAST(sales.total_sold AS FLOAT) / 365.0),
            0
        )
    END AS days_of_stock_remaining
FROM inventory i
JOIN stores s   ON i.store_id = s.store_id
JOIN products p ON i.product_id = p.product_id
LEFT JOIN (
    SELECT store_id, product_id, SUM(quantity_sold) AS total_sold
    FROM sales_transactions
    WHERE sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY store_id, product_id
) sales ON sales.store_id = i.store_id AND sales.product_id = i.product_id
WHERE i.quantity_on_hand > 300
   OR COALESCE(sales.total_sold, 0) < 20
ORDER BY i.quantity_on_hand DESC;


-- ============================================================================
-- Q4: Average days to deliver for each supplier
-- ============================================================================

SELECT
    sup.supplier_id,
    sup.supplier_name,
    sup.contact_person,
    COUNT(po.po_id)                                                     AS total_orders,
    SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END)      AS delivered_orders,
    SUM(CASE WHEN po.delivery_date IS NULL THEN 1 ELSE 0 END)          AS pending_orders,
    ROUND(
        AVG(
            CASE WHEN po.delivery_date IS NOT NULL
            THEN julianday(po.delivery_date) - julianday(po.order_date)
            END
        ), 1
    )                                                                   AS avg_delivery_days,
    MIN(
        CASE WHEN po.delivery_date IS NOT NULL
        THEN CAST(julianday(po.delivery_date) - julianday(po.order_date) AS INTEGER)
        END
    )                                                                   AS min_delivery_days,
    MAX(
        CASE WHEN po.delivery_date IS NOT NULL
        THEN CAST(julianday(po.delivery_date) - julianday(po.order_date) AS INTEGER)
        END
    )                                                                   AS max_delivery_days
FROM suppliers sup
LEFT JOIN purchase_orders po ON sup.supplier_id = po.supplier_id
GROUP BY sup.supplier_id
ORDER BY avg_delivery_days;


-- ============================================================================
-- Q5: Supplier reliability — on-time delivery rate
-- ============================================================================
-- "On-time" defined as delivery within 7 days of order.
-- ============================================================================

SELECT
    sup.supplier_id,
    sup.supplier_name,
    COUNT(po.po_id)                                     AS total_orders,
    SUM(CASE WHEN po.delivery_date IS NOT NULL
             AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
        THEN 1 ELSE 0 END)                             AS on_time_deliveries,
    SUM(CASE WHEN po.delivery_date IS NOT NULL
             AND (julianday(po.delivery_date) - julianday(po.order_date)) > 7
        THEN 1 ELSE 0 END)                             AS late_deliveries,
    SUM(CASE WHEN po.delivery_date IS NULL
        THEN 1 ELSE 0 END)                             AS pending_orders,
    ROUND(
        100.0 * SUM(CASE WHEN po.delivery_date IS NOT NULL
                         AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
                    THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END), 0),
        1
    )                                                   AS on_time_pct,
    CASE
        WHEN ROUND(
            100.0 * SUM(CASE WHEN po.delivery_date IS NOT NULL
                             AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
                        THEN 1 ELSE 0 END)
            / NULLIF(SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END), 0),
            1
        ) >= 80 THEN 'EXCELLENT'
        WHEN ROUND(
            100.0 * SUM(CASE WHEN po.delivery_date IS NOT NULL
                             AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
                        THEN 1 ELSE 0 END)
            / NULLIF(SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END), 0),
            1
        ) >= 60 THEN 'GOOD'
        WHEN ROUND(
            100.0 * SUM(CASE WHEN po.delivery_date IS NOT NULL
                             AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
                        THEN 1 ELSE 0 END)
            / NULLIF(SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END), 0),
            1
        ) >= 40 THEN 'FAIR'
        ELSE 'POOR'
    END                                                 AS reliability_rating
FROM suppliers sup
LEFT JOIN purchase_orders po ON sup.supplier_id = po.supplier_id
GROUP BY sup.supplier_id
ORDER BY on_time_pct DESC;


-- ============================================================================
-- Q6: Optimal reorder point for each product-store combination
-- ============================================================================
-- Reorder Point = (Avg Daily Sales × Avg Lead Time) + Safety Stock
-- Safety Stock = Avg Daily Sales × Safety Days (3 days)
-- ============================================================================

WITH daily_sales AS (
    SELECT
        st.store_id,
        st.product_id,
        ROUND(CAST(SUM(st.quantity_sold) AS FLOAT) / 365.0, 2) AS avg_daily_sales
    FROM sales_transactions st
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY st.store_id, st.product_id
),
supplier_lead_time AS (
    SELECT
        p.product_id,
        COALESCE(
            AVG(
                CASE WHEN po.delivery_date IS NOT NULL
                THEN julianday(po.delivery_date) - julianday(po.order_date)
                END
            ),
            7  -- default 7 days if no delivery data
        ) AS avg_lead_time_days
    FROM products p
    LEFT JOIN purchase_orders po ON po.supplier_id = p.supplier_id
    GROUP BY p.product_id
)
SELECT
    s.store_name,
    p.product_name,
    p.category,
    i.quantity_on_hand,
    ds.avg_daily_sales,
    ROUND(slt.avg_lead_time_days, 1) AS avg_lead_time,
    ROUND(ds.avg_daily_sales * slt.avg_lead_time_days + ds.avg_daily_sales * 3, 0) AS reorder_point,
    CASE
        WHEN i.quantity_on_hand <= ROUND(ds.avg_daily_sales * slt.avg_lead_time_days + ds.avg_daily_sales * 3, 0)
        THEN 'REORDER NOW'
        ELSE 'OK'
    END AS action_needed
FROM inventory i
JOIN stores s       ON i.store_id = s.store_id
JOIN products p     ON i.product_id = p.product_id
JOIN daily_sales ds ON ds.store_id = i.store_id AND ds.product_id = i.product_id
JOIN supplier_lead_time slt ON slt.product_id = i.product_id
ORDER BY action_needed DESC, i.quantity_on_hand ASC;

-- ============================================================================
-- End of Inventory Analysis Queries
-- ============================================================================
