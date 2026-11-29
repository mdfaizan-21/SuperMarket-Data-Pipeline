-- ============================================================================
-- MegaMart Supermarket Chain - Database Schema
-- Version: 1.0
-- Database: SQLite
-- Description: Normalized (3NF) relational schema for the MegaMart
--              supermarket chain data pipeline.
-- ============================================================================

-- Enable foreign key enforcement (SQLite requires this per connection)
PRAGMA foreign_keys = ON;

-- ============================================================================
-- Drop existing tables (in reverse dependency order for clean re-creation)
-- ============================================================================
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS inventory;
DROP TABLE IF EXISTS sales_transactions;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS stores;

-- ============================================================================
-- 1. STORES TABLE
-- Stores information about all 5 MegaMart retail locations in Hyderabad.
-- ============================================================================
CREATE TABLE stores (
    store_id        INTEGER     PRIMARY KEY,
    store_name      TEXT        NOT NULL,
    location        TEXT        NOT NULL,
    manager_name    TEXT,                       -- Nullable: some stores have missing manager data
    phone           TEXT,
    opening_date    DATE,

    -- Constraints
    CONSTRAINT chk_store_id_positive CHECK (store_id > 0)
);

-- ============================================================================
-- 2. PRODUCTS TABLE
-- Master catalog of all products sold across the supermarket chain.
-- ============================================================================
CREATE TABLE products (
    product_id      INTEGER     PRIMARY KEY,
    product_name    TEXT        NOT NULL,
    category        TEXT        NOT NULL,
    unit_price      REAL        NOT NULL,
    supplier_id     INTEGER,

    -- Constraints
    CONSTRAINT chk_product_id_range  CHECK (product_id >= 1000),
    CONSTRAINT chk_unit_price_positive CHECK (unit_price > 0),
    CONSTRAINT fk_product_supplier   FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
);

-- ============================================================================
-- 3. SUPPLIERS TABLE
-- Information about product suppliers / vendors.
-- ============================================================================
CREATE TABLE suppliers (
    supplier_id     INTEGER     PRIMARY KEY,
    supplier_name   TEXT        NOT NULL,
    contact_person  TEXT,                       -- Nullable: some contacts missing
    phone           TEXT,
    email           TEXT,
    address         TEXT,

    -- Constraints
    CONSTRAINT chk_supplier_id_range CHECK (supplier_id >= 500)
);

-- ============================================================================
-- 4. SALES_TRANSACTIONS TABLE
-- Records every sales transaction across all 5 stores.
-- This is the fact table - largest table (~10,000 rows).
-- ============================================================================
CREATE TABLE sales_transactions (
    transaction_id  INTEGER     PRIMARY KEY,
    store_id        INTEGER     NOT NULL,
    product_id      INTEGER     NOT NULL,
    quantity_sold   INTEGER     NOT NULL,
    unit_price      REAL        NOT NULL,       -- Price at time of sale (may differ from catalog)
    sale_date       DATE        NOT NULL,
    payment_method  TEXT        DEFAULT 'Cash',

    -- Constraints
    CONSTRAINT chk_txn_id_range      CHECK (transaction_id >= 50000),
    CONSTRAINT chk_quantity_positive  CHECK (quantity_sold > 0),
    CONSTRAINT chk_sale_price_positive CHECK (unit_price > 0),

    -- Foreign Keys
    CONSTRAINT fk_sale_store   FOREIGN KEY (store_id)   REFERENCES stores(store_id),
    CONSTRAINT fk_sale_product FOREIGN KEY (product_id)  REFERENCES products(product_id)
);

-- ============================================================================
-- 5. INVENTORY TABLE
-- Tracks current stock levels of each product at each store.
-- ============================================================================
CREATE TABLE inventory (
    inventory_id        INTEGER     PRIMARY KEY,
    store_id            INTEGER     NOT NULL,
    product_id          INTEGER     NOT NULL,
    quantity_on_hand    INTEGER     NOT NULL DEFAULT 0,
    reorder_level       INTEGER     DEFAULT 50,
    last_restock_date   DATE,

    -- Constraints
    CONSTRAINT chk_qty_non_negative  CHECK (quantity_on_hand >= 0),

    -- Foreign Keys
    CONSTRAINT fk_inv_store   FOREIGN KEY (store_id)   REFERENCES stores(store_id),
    CONSTRAINT fk_inv_product FOREIGN KEY (product_id)  REFERENCES products(product_id),

    -- Unique constraint: one inventory record per product per store
    CONSTRAINT uq_store_product UNIQUE (store_id, product_id)
);

-- ============================================================================
-- 6. PURCHASE_ORDERS TABLE
-- Tracks purchase orders placed with suppliers for restocking.
-- ============================================================================
CREATE TABLE purchase_orders (
    po_id           INTEGER     PRIMARY KEY,
    supplier_id     INTEGER     NOT NULL,
    product_id      INTEGER     NOT NULL,
    store_id        INTEGER     NOT NULL,
    order_date      DATE        NOT NULL,
    expected_date   DATE,
    delivery_date   DATE,                       -- Nullable: NULL for pending/cancelled orders
    quantity        INTEGER     NOT NULL,
    total_cost      REAL,
    status          TEXT        NOT NULL DEFAULT 'Pending',

    -- Constraints
    CONSTRAINT chk_po_id_range       CHECK (po_id >= 70000),
    CONSTRAINT chk_po_qty_positive   CHECK (quantity > 0),
    CONSTRAINT chk_po_status         CHECK (status IN ('Pending', 'Delivered', 'Cancelled', 'In Transit')),

    -- Foreign Keys
    CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
    CONSTRAINT fk_po_product  FOREIGN KEY (product_id)  REFERENCES products(product_id),
    CONSTRAINT fk_po_store    FOREIGN KEY (store_id)    REFERENCES stores(store_id)
);

-- ============================================================================
-- INDEXES for query performance
-- ============================================================================

-- Sales: frequent lookups by store, product, and date
CREATE INDEX idx_sales_store_id    ON sales_transactions(store_id);
CREATE INDEX idx_sales_product_id  ON sales_transactions(product_id);
CREATE INDEX idx_sales_date        ON sales_transactions(sale_date);
CREATE INDEX idx_sales_store_date  ON sales_transactions(store_id, sale_date);

-- Inventory: frequent lookups by store-product pair
CREATE INDEX idx_inv_store_id      ON inventory(store_id);
CREATE INDEX idx_inv_product_id    ON inventory(product_id);

-- Purchase Orders: frequent lookups by supplier and status
CREATE INDEX idx_po_supplier_id    ON purchase_orders(supplier_id);
CREATE INDEX idx_po_status         ON purchase_orders(status);
CREATE INDEX idx_po_store_id       ON purchase_orders(store_id);

-- Products: category-based queries
CREATE INDEX idx_product_category  ON products(category);

-- ============================================================================
-- End of Schema
-- ============================================================================
