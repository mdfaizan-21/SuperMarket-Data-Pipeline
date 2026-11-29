# MegaMart Database Schema Design Document

## 1. Overview

This document explains the design decisions behind the MegaMart supermarket chain's relational database schema. The schema is designed to consolidate sales, inventory, and supplier data from 5 retail stores located across Hyderabad, India.

## 2. Design Principles

### 2.1 Normalization (Third Normal Form - 3NF)

The schema strictly follows **Third Normal Form** to:
- Eliminate data redundancy
- Prevent update/insert/delete anomalies
- Ensure data integrity

**1NF Compliance:**
- All columns contain atomic (indivisible) values
- Each row is uniquely identifiable via primary keys
- No repeating groups

**2NF Compliance:**
- All non-key attributes are fully functionally dependent on the entire primary key
- No partial dependencies exist

**3NF Compliance:**
- No transitive dependencies — every non-key attribute depends directly on the primary key, not on another non-key attribute

### 2.2 Referential Integrity

All relationships are enforced via foreign key constraints:
- `sales_transactions.store_id` → `stores.store_id`
- `sales_transactions.product_id` → `products.product_id`
- `inventory.store_id` → `stores.store_id`
- `inventory.product_id` → `products.product_id`
- `purchase_orders.supplier_id` → `suppliers.supplier_id`
- `purchase_orders.product_id` → `products.product_id`
- `purchase_orders.store_id` → `stores.store_id`
- `products.supplier_id` → `suppliers.supplier_id`

## 3. Entity-Relationship Model

```
┌─────────────┐       ┌─────────────────────┐       ┌─────────────┐
│  STORES     │──────<│  SALES_TRANSACTIONS  │>──────│  PRODUCTS   │
│             │       │  (Fact Table)        │       │             │
│ store_id PK │       │ transaction_id PK    │       │ product_id  │
│ store_name  │       │ store_id FK          │       │ product_name│
│ location    │       │ product_id FK        │       │ category    │
│ manager_name│       │ quantity_sold        │       │ unit_price  │
│ phone       │       │ unit_price           │       │ supplier_id │
│ opening_date│       │ sale_date            │       └──────┬──────┘
└──────┬──────┘       │ payment_method       │              │
       │              └─────────────────────┘              │
       │                                                    │
       │              ┌─────────────────────┐              │
       └─────────────<│  INVENTORY           │>─────────────┘
       │              │                     │              │
       │              │ inventory_id PK     │              │
       │              │ store_id FK         │              │
       │              │ product_id FK       │              │
       │              │ quantity_on_hand    │              │
       │              │ reorder_level       │              │
       │              │ last_restock_date   │              │
       │              └─────────────────────┘              │
       │                                                    │
       │              ┌─────────────────────┐       ┌──────┴──────┐
       └─────────────<│  PURCHASE_ORDERS     │>──────│  SUPPLIERS  │
                      │                     │       │             │
                      │ po_id PK            │       │ supplier_id │
                      │ supplier_id FK      │       │ supplier_name│
                      │ product_id FK       │       │ contact_person│
                      │ store_id FK         │       │ phone       │
                      │ order_date          │       │ email       │
                      │ expected_date       │       │ address     │
                      │ delivery_date       │       └─────────────┘
                      │ quantity            │
                      │ total_cost          │
                      │ status              │
                      └─────────────────────┘
```

## 4. Table Design Decisions

### 4.1 Stores Table
- **manager_name nullable**: The dataset has known NULL values for some store managers (e.g., store_id 4). We allow NULL rather than using placeholder values to maintain data accuracy.
- **phone included**: Added for contact information completeness.

### 4.2 Products Table
- **unit_price CHECK constraint**: `unit_price > 0` prevents the known data quality issue of negative prices from entering the database. Invalid records are caught during ETL.
- **supplier_id FK**: Links each product to its primary supplier, enabling supplier performance tracking.
- **product_id range check**: `product_id >= 1000` matches the expected ID range in the dataset.

### 4.3 Sales Transactions Table
- **unit_price stored separately**: Even though products have a catalog price, the sale price is stored independently to handle discounts, price changes over time, and historical accuracy.
- **payment_method**: Added to enable future payment analytics.
- **Composite index on (store_id, sale_date)**: Optimizes the most common query pattern — filtering sales by store and time period.

### 4.4 Inventory Table
- **UNIQUE constraint on (store_id, product_id)**: Ensures one inventory record per product per store, preventing confusion from duplicate entries.
- **reorder_level**: Default threshold of 50 units, used by the inventory optimizer in Phase 4.
- **quantity_on_hand >= 0**: Prevents negative stock levels.

### 4.5 Suppliers Table
- **contact_person nullable**: Known data quality issue — some suppliers lack contact information.
- **phone, email, address**: Contact details for procurement workflows.

### 4.6 Purchase Orders Table
- **delivery_date nullable**: Orders that are pending or cancelled have no delivery date.
- **status CHECK constraint**: Restricted to `('Pending', 'Delivered', 'Cancelled', 'In Transit')` for data consistency.
- **total_cost**: Pre-calculated for reporting efficiency.

## 5. Indexing Strategy

| Index | Table | Columns | Justification |
|-------|-------|---------|---------------|
| idx_sales_store_id | sales_transactions | store_id | Filter sales by store |
| idx_sales_product_id | sales_transactions | product_id | Join with products |
| idx_sales_date | sales_transactions | sale_date | Time-based filtering |
| idx_sales_store_date | sales_transactions | store_id, sale_date | Store + time range queries |
| idx_inv_store_id | inventory | store_id | Inventory lookups by store |
| idx_inv_product_id | inventory | product_id | Inventory lookups by product |
| idx_po_supplier_id | purchase_orders | supplier_id | Supplier performance queries |
| idx_po_status | purchase_orders | status | Filter by order status |
| idx_product_category | products | category | Category-based analytics |

## 6. Data Quality Handling at Schema Level

The schema includes constraints that act as a **first line of defense** against bad data:

| Issue | Constraint |
|-------|-----------|
| Negative prices | `CHECK (unit_price > 0)` on products and sales |
| Zero/negative quantities | `CHECK (quantity_sold > 0)`, `CHECK (quantity > 0)` |
| Negative inventory | `CHECK (quantity_on_hand >= 0)` |
| Invalid order status | `CHECK (status IN (...))` |
| Duplicate inventory records | `UNIQUE (store_id, product_id)` |
| Orphaned references | Foreign key constraints on all relationship columns |

> **Note**: Additional data quality checks (duplicates, future dates, format inconsistencies) are handled in the Python ETL layer (Phase 2).
