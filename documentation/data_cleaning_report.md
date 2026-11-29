# Data Cleaning Report

**Pipeline Run**: 2026-11-29
**Data Period**: January 2024 – December 2024
**Database**: SQLite (`database/megamart.db`)

---

## 1. Executive Summary

The ETL pipeline processed **2,398 raw records** across 6 CSV files, identified **225 data quality issues**, and successfully loaded **2,234 clean records** into the MegaMart database. A total of **164 records were rejected** due to critical issues that could not be automatically resolved.

| Table | Raw Rows | Loaded | Rejected | Issues Found |
|-------|----------|--------|----------|--------------|
| stores | 5 | 5 | 0 | 1 |
| suppliers | 5 | 5 | 0 | 3 |
| products | 14 | 13 | 1 | 2 |
| sales_transactions | 2,004 | 1,846 | 158 | 158 |
| inventory | 70 | 65 | 5 | 5 |
| purchase_orders | 300 | 300 | 0 | 56 |
| **TOTAL** | **2,398** | **2,234** | **164** | **225** |

---

## 2. Issues by Type

| Issue Type | Count | Severity | Action Taken |
|-----------|-------|----------|-------------|
| INVALID_REFERENCE | 142 | Critical | Records rejected — FK references non-existent IDs |
| MISSING_VALUE | 58 | Informational | Kept as NULL (manager_name, contact_person, delivery_date) |
| DUPLICATE | 14 | Critical | Duplicate records removed (kept first occurrence) |
| FUTURE_DATE | 5 | Critical | Records with dates beyond 2024-12-31 rejected |
| FORMAT_INCONSISTENCY | 2 | Minor | Phone numbers normalized to 10-digit format |
| INVALID_PRICE | 2 | Critical | Negative price → absolute value; zero price → rejected |
| INVALID_QUANTITY | 2 | Critical | Negative quantities rejected |

---

## 3. Detailed Issue Analysis

### 3.1 Duplicate Records (14 found, 14 removed)

**Detection method**: Rows with identical `(store_id, product_id, quantity_sold, unit_price, sale_date)` combinations were flagged as duplicates regardless of `transaction_id`.

**Rationale**: The data generator created records with different transaction IDs but identical business data, simulating a common real-world issue where the same transaction gets recorded multiple times.

**Action**: First occurrence kept, subsequent duplicates removed.

### 3.2 Invalid References (142 found, 142 rejected)

Two types of referential integrity violations were detected:

1. **Invalid store_id = 99** (3 records): Three sales transactions referenced `store_id = 99`, which does not exist in the stores table. These were rejected to maintain FK integrity.

2. **Invalid product_id = 1007** (~139 records): Product 1007 (Turmeric Powder 100g) had `unit_price = 0.00` and was rejected during product loading. All subsequent sales transactions referencing this product were also rejected due to cascading referential integrity enforcement.

**Lesson learned**: Data quality issues in dimension tables (products) cascade into fact tables (sales), amplifying the impact. Fixing upstream issues first minimizes downstream rejections.

### 3.3 Missing Values (58 found, 0 rejected)

| Field | Table | Count | Action |
|-------|-------|-------|--------|
| delivery_date | purchase_orders | 56 | Kept as NULL (represents pending/cancelled orders) |
| manager_name | stores | 1 | Kept as NULL (store_id 4 — Kukatpally Store) |
| contact_person | suppliers | 1 | Kept as NULL (supplier_id 3 — Fresh Produce Co) |

**Rationale**: NULL values in these fields represent legitimate business states (pending deliveries, vacant positions, incomplete records), not data corruption. They are preserved rather than filled with placeholders.

### 3.4 Future Dates (5 found, 5 rejected)

Five sales transactions had `sale_date` in 2025, which is outside the valid data period (Jan–Dec 2024):

| Transaction | Date | Action |
|-------------|------|--------|
| 50050 | 2025-01-08 | Rejected |
| 50200 | 2025-04-07 | Rejected |
| 50500 | 2025-06-25 | Rejected |
| 50800 | 2025-04-19 | Rejected |
| 51200 | 2025-06-05 | Rejected |

### 3.5 Invalid Prices (2 found)

| Product ID | Product Name | Raw Price | Action |
|-----------|-------------|-----------|--------|
| 1005 | Refined Oil 1L | -100.00 | Corrected to 100.00 (absolute value) |
| 1007 | Turmeric Powder 100g | 0.00 | Rejected (zero cannot be corrected with abs) |

### 3.6 Phone Format Inconsistencies (2 found, 2 fixed)

| Supplier ID | Original Format | Normalized |
|------------|----------------|-----------|
| 2 | +91-9000000002 | 9000000002 |
| 4 | 919000000004 | 9000000004 |

**Method**: Stripped country code prefixes (`+91-`, `91`) and separators to standardize to a 10-digit format.

### 3.7 Negative Quantities (2 found, 2 rejected)

Transactions 50150 and 50650 had `quantity_sold = -2`. These represent invalid data (possibly returns miscoded as sales) and were rejected.

---

## 4. Data Cleaning Decisions

| Decision | Rationale |
|----------|-----------|
| Reject zero-price products | A price of exactly zero is not a valid catalog price; it likely indicates a data entry error that cannot be safely auto-corrected |
| Fix negative prices with abs() | A negative price of -100 likely means the minus sign was erroneously entered; the absolute value is a reasonable correction |
| Reject negative quantities | Negative quantities could represent returns, but without a return flag, they should not be loaded as regular sales |
| Keep NULL manager_name | A vacant or unassigned manager position is a valid business state |
| Keep NULL delivery_date | Pending or cancelled orders legitimately have no delivery date |
| Normalize phones to 10 digits | Indian mobile numbers are 10 digits; country codes are metadata not stored in this field |
| Reject future dates | The dataset covers 2024 only; 2025 dates are clearly erroneous |
| Cascading FK rejection | If a product is rejected, all sales referencing it must also be rejected to maintain referential integrity |

---

## 5. Recommendations

1. **Fix product 1007 at source**: The Turmeric Powder 100g product needs a valid price assigned. Once corrected, ~139 sales transactions currently rejected can be recovered.
2. **Investigate store_id 99**: Three transactions reference a non-existent store. These may indicate a planned store expansion or a data entry error.
3. **Assign manager to Kukatpally Store**: Store 4 has no manager on record.
4. **Standardize phone format at input**: Enforce a consistent phone format during data collection to prevent format inconsistencies.

---

## 6. Output Files

| File | Description |
|------|-------------|
| `outputs/etl_log.txt` | Detailed log with every issue at DEBUG level |
| `data/processed/stores.csv` | Cleaned stores data |
| `data/processed/suppliers.csv` | Cleaned suppliers with normalized phones |
| `data/processed/products.csv` | Cleaned products (13 of 14 loaded) |
| `data/processed/sales_transactions.csv` | Cleaned sales data |
| `data/processed/inventory.csv` | Cleaned inventory data |
| `data/processed/purchase_orders.csv` | Cleaned purchase orders |
| `database/megamart.db` | Loaded SQLite database |
