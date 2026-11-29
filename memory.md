# 📝 Memory — Project Development Log

This file tracks all changes, strategies, methodologies, and implementation details across each phase of the MegaMart Supermarket Data Engineering project.

---

## Phase 1: Schema Design & Project Structure

**Date**: 2026-11-29
**Branch**: `phase1/schema-design-and-project-structure`

### What was done
1. **Created the project directory structure** following the recommended layout:
   - `database/` — SQL scripts
   - `data/raw/` and `data/processed/` — Raw and cleaned CSV data
   - `scripts/` — Python files
   - `outputs/` — Reports, dashboards, generated CSVs
   - `documentation/` — Technical documentation

2. **Designed a normalized relational database schema (3NF)** with 6 tables:
   - `stores` (5 records) — Store location information
   - `products` (~100 records) — Product catalog with 12 categories
   - `sales_transactions` (~10,000 records) — The main fact table
   - `inventory` (~500 records) — Stock levels per product per store
   - `suppliers` (~20 records) — Vendor information
   - `purchase_orders` (~500 records) — Restocking orders

3. **Implemented database constraints** as the first line of defense against data quality issues:
   - `CHECK` constraints for positive prices, quantities, valid status values
   - `FOREIGN KEY` constraints for all relationships
   - `UNIQUE` constraint on `(store_id, product_id)` in inventory table
   - `NOT NULL` on critical fields

4. **Created performance indexes** on frequently queried columns:
   - Composite index on `(store_id, sale_date)` for time-based store queries
   - Individual indexes on all foreign key columns
   - Category index on products for analytics

5. **Written comprehensive documentation**:
   - `documentation/schema_design.md` — Design decisions, normalization proof, ER model, indexing strategy
   - Updated `README.md` with project overview, structure, and setup instructions

6. **Added `.gitignore`** to exclude database files, Python cache, IDE configs, and OS files

### Strategy & Methodology
- **Normalization-first approach**: Started by identifying entities and relationships from the capstone document, then verified each table against 1NF → 2NF → 3NF rules.
- **Defense-in-depth for data quality**: Schema constraints catch invalid data at the database level; Python ETL (Phase 2) handles issues that SQL constraints can't (duplicates, format inconsistencies, future dates).
- **Index design based on query patterns**: Analyzed the analysis queries from Problems 3-5 to determine which columns need indexes.

### Key Design Decisions
| Decision | Rationale |
|----------|-----------|
| `manager_name` nullable | Known NULL values in dataset (store_id 4); placeholder values would be misleading |
| Separate `unit_price` in sales | Captures actual sale price vs. catalog price for historical accuracy |
| `delivery_date` nullable | Cancelled/pending orders have no delivery date |
| `UNIQUE(store_id, product_id)` on inventory | Prevents duplicate inventory records for the same product at the same store |
| Status CHECK constraint | Restricts to known values, prevents typos and inconsistencies |

### Files Changed
- `database/create_schema.sql` — **NEW** — Complete schema with 6 tables, constraints, indexes
- `documentation/schema_design.md` — **NEW** — Design documentation
- `README.md` — **UPDATED** — Full project README
- `.gitignore` — **NEW** — Git ignore rules
- `.gitkeep` files — **NEW** — Preserve empty directory structure

---
