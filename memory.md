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


## Phase 2: Data Generation & ETL Pipeline

**Date**: 2026-11-29
**Branch**: `phase2/data-generation-and-etl-pipeline`

### What was done

1. **Enhanced the sample data generator** (`scripts/generate_sample_data.py`):
   - Based on the provided reference generator with added data quality issues
   - Added `random.seed(42)` for reproducible data generation
   - Added 5 future dates (2025) in sales transactions
   - Added 3 invalid store_id references (store_id=99)
   - Added 2 negative quantity records
   - Added missing contact_person for supplier_id 3
   - Total: 10 distinct types of data quality issues across 6 CSV files

2. **Updated the database schema** (`database/create_schema.sql` v2):
   - Aligned columns to match the actual CSV data sources
   - Removed columns not present in data: `stores.phone`, `stores.opening_date`, `suppliers.email`, `suppliers.address`, `sales_transactions.payment_method`
   - Added `total_amount` to sales_transactions (computed field in CSV)
   - Simplified purchase_orders to match CSV: `po_id, supplier_id, order_date, delivery_date`

3. **Built the data validation module** (`scripts/data_validation.py`):
   - 7 validation functions, each returns `(clean_rows, issues)` or `(valid_rows, rejected_rows, issues)`
   - `check_duplicates()` — Composite key-based duplicate detection
   - `check_missing_values()` — NULL/empty field detection with optional defaults
   - `check_positive_number()` — Positive value enforcement with configurable fix strategies
   - `check_date_range()` — Date boundary validation
   - `check_referential_integrity()` — Foreign key validation against loaded ID sets
   - `normalize_phone()` — Phone format standardization (strip country codes)
   - `validate_total_amount()` — Cross-field calculation verification
   - `summarize_issues()` — Aggregation helper for reporting

4. **Built the ETL pipeline** (`scripts/data_loader.py`):
   - Class-based design (`MegaMartETL`) with separate methods per table
   - Loads tables in dependency order: stores → suppliers → products → sales → inventory → POs
   - Dual logging: detailed DEBUG to file, summary INFO to console
   - Saves cleaned data to `data/processed/` as CSV files
   - Generates comprehensive summary report with counts by table and issue type
   - Database verification step (confirms row counts after loading)

5. **Executed the full pipeline** successfully:
   - Generated 2,398 raw records across 6 CSV files
   - Identified and handled 225 data quality issues
   - Loaded 2,234 clean records into SQLite
   - Rejected 164 records (duplicates, invalid refs, future dates, bad values)

6. **Wrote the data cleaning report** (`documentation/data_cleaning_report.md`):
   - Executive summary with before/after counts
   - Detailed analysis of each issue type
   - Documented every cleaning decision with rationale
   - Recommendations for upstream data quality improvements

### Strategy & Methodology

- **Schema-data alignment**: Updated the Phase 1 schema to match the actual CSV structure from the data generator. This is a realistic workflow — you design a schema from requirements, then refine it when you receive real data.
- **Cascading validation**: Tables are loaded in FK dependency order. When product 1007 (zero price) was rejected, all 139 sales transactions referencing it were automatically rejected by the FK validator — demonstrating defense-in-depth.
- **Fix vs. Reject strategy**: Recoverable issues (negative price → absolute value, inconsistent phone format → normalize) are fixed and loaded. Irrecoverable issues (zero price, future dates, non-existent store IDs, negative quantities) are rejected and logged.
- **Reproducibility**: `random.seed(42)` ensures the same data is generated every time, making the pipeline deterministic and testable.

### Key Design Decisions
| Decision | Rationale |
|----------|-----------|
| Composite key for duplicate detection | Using `(store_id, product_id, qty, price, date)` catches duplicates even with different transaction_ids |
| Reject zero prices, fix negative | Zero can't be meaningfully corrected; negative likely a sign error |
| Reject future dates entirely | No reasonable auto-correction for wrong-year dates |
| Cascading FK rejection | Maintaining referential integrity is non-negotiable; better to lose data than load inconsistent records |
| Load order: stores/suppliers first | Dimension tables must exist before fact tables to validate FK references |
| Dual logging (file + console) | Console shows progress; file captures every issue for auditing |

### Pipeline Results Summary
```
Table                     Loaded   Rejected   Issues
stores                         5          0        1
suppliers                      5          0        3
products                      13          1        2
sales_transactions          1846        158      158
inventory                     65          5        5
purchase_orders              300          0       56
TOTAL                       2234        164      225
```

### Files Changed
- `scripts/generate_sample_data.py` — **NEW** — Enhanced data generator with 10 quality issue types
- `scripts/data_validation.py` — **NEW** — 7 validation functions + summary helper
- `scripts/data_loader.py` — **NEW** — Full ETL pipeline with logging and reporting
- `database/create_schema.sql` — **UPDATED** — Schema v2 aligned with actual CSV data
- `documentation/data_cleaning_report.md` — **NEW** — Comprehensive cleaning report
- `data/raw/*.csv` — **GENERATED** — 6 raw CSV files (2,398 total records)
- `data/processed/*.csv` — **GENERATED** — 6 cleaned CSV files
- `outputs/etl_log.txt` — **GENERATED** — Detailed ETL execution log

---


## Phase 3: Sales Performance Analysis

**Date**: 2026-11-29
**Branch**: `phase3/sales-performance-analysis`

### What was done

1. **Created SQL analysis queries** (`database/sales_analysis.sql`):
   - Q1: Store revenue rankings — `SUM(qty * price)` grouped by store
   - Q2: Top 5 best-selling products — aggregate quantity, rank descending
   - Q3: Store rankings — `RANK()` window function on revenue and transaction count
   - Q4: Top products per store — `ROW_NUMBER() OVER (PARTITION BY store_id)` to get top 3 per store
   - Q5: Month-on-month trends — `LAG()` window function for MoM growth percentage
   - Q6: Product diversity — `COUNT(DISTINCT product_id)` per store

2. **Built Python sales reporter** (`scripts/sales_reporter.py`):
   - Executes all 6 queries against the SQLite database
   - Saves each result as a CSV file in `outputs/`
   - Generates 3 matplotlib charts (bar, horizontal bar, line)
   - Produces a markdown insights report with tables and recommendations
   - Handles missing matplotlib gracefully (skips charts, still runs queries)

3. **Generated outputs**:
   - 6 CSV result files (`q1_store_revenue.csv` through `q6_product_diversity.csv`)
   - 3 chart images (store revenue comparison, top products bar, monthly trends)
   - Sales insights markdown report with key findings and recommendations

### Key Findings
- **Top revenue store**: Banjara Hills Store (₹225,455) — upscale residential area
- **Lowest revenue store**: Kukatpally Store (₹210,590) — but has highest transaction count (384)
- **Top product**: Mineral Water 1L (838 units) — high volume, low price
- **Most valuable product**: Basmati Rice 5kg — highest revenue contributor across all stores
- **All stores sell 13 unique products** across 7 categories — equal product diversity

### Strategy & Methodology
- **Window functions for ranking**: Used `RANK()` and `ROW_NUMBER()` for multi-dimensional store/product rankings without subqueries.
- **LAG() for trend analysis**: Month-over-month comparison using `LAG()` window function partitioned by store.
- **Charts for visual storytelling**: Bar charts for comparisons, line charts for trends — the most effective chart types for this data.
- **Automated insights**: The report generator programmatically extracts key findings from query results, making it repeatable.

### Files Changed
- `database/sales_analysis.sql` — **NEW** — 6 analysis queries with detailed comments
- `scripts/sales_reporter.py` — **NEW** — Query executor, CSV exporter, chart generator, insights reporter
- `outputs/q1_store_revenue.csv` through `q6_product_diversity.csv` — **GENERATED**
- `outputs/charts/store_revenue_comparison.png` — **GENERATED**
- `outputs/charts/top_products_bar.png` — **GENERATED**
- `outputs/charts/monthly_trends.png` — **GENERATED**
- `outputs/sales_insights.md` — **GENERATED** — Key findings and recommendations

---


## Phase 4: Inventory Optimization

**Date**: 2026-11-29
**Branch**: `phase4/inventory-optimization`

### What was done

1. **Created inventory analysis SQL queries** (`database/inventory_analysis.sql`):
   - Q1: Low stock / out-of-stock alerts with severity levels (OUT OF STOCK, CRITICAL, LOW)
   - Q2: Sales velocity — avg daily units sold per product, using `COUNT(DISTINCT sale_date)`
   - Q3: Overstock candidates — high inventory + low sales, with days-of-stock-remaining calculation
   - Q4: Supplier delivery performance — avg/min/max delivery days per supplier
   - Q5: Supplier reliability — on-time delivery rate (≤7 days threshold) with ratings
   - Q6: Optimal reorder point — `(avg_daily_sales × lead_time) + safety_stock` using CTEs

2. **Built Python inventory optimizer** (`scripts/inventory_optimizer.py`):
   - Executes all 6 analyses and saves results as CSV files
   - Generates inventory status pie chart and supplier scorecard bar chart
   - Produces markdown insights report with stock alerts, velocity rankings, supplier scorecard, and reorder recommendations
   - Reorder formula: `Reorder Point = (Avg Daily Sales × Avg Lead Time) + (Avg Daily Sales × 3 days safety)`

3. **Generated outputs**:
   - 6 CSV files (low_stock_alert, sales_velocity, overstock_candidates, supplier_performance, supplier_scorecard, reorder_recommendations)
   - 2 charts (inventory status pie, supplier scorecard bar)
   - Inventory insights markdown report

### Key Findings
- **4 items out of stock**: Wheat Flour (HITEC), Paneer (Banjara), Basmati Rice (Ameerpet & Kukatpally)
- **12 total low-stock alerts** across all stores
- **Fastest moving product**: Mineral Water 1L at 2.3 units/day
- **Best supplier**: XYZ Foods Distribution (47.1% on-time) — all suppliers below 50% on-time
- **4 product-store combinations need immediate reorder**

### Strategy & Methodology
- **Reorder point formula**: Industry-standard approach using average daily sales, supplier lead time, and safety stock buffer (3 days).
- **Supplier scoring**: On-time defined as ≤7 days from order to delivery. Rating bands: Excellent (≥80%), Good (≥60%), Fair (≥40%), Poor (<40%).
- **CTE-based queries**: Used Common Table Expressions for multi-step calculations (daily sales → lead time → reorder point) keeping queries readable.

### Files Changed
- `database/inventory_analysis.sql` — **NEW** — 6 inventory/supplier queries
- `scripts/inventory_optimizer.py` — **NEW** — Analyzer, chart generator, report builder
- `outputs/low_stock_alert.csv` through `outputs/reorder_recommendations.csv` — **GENERATED**
- `outputs/charts/inventory_status.png` — **GENERATED**
- `outputs/charts/supplier_scorecard.png` — **GENERATED**
- `outputs/inventory_insights.md` — **GENERATED**

---


## Phase 5: Store Performance Dashboard

**Date**: 2026-11-29
**Branch**: `phase5/store-performance-dashboard`

### What was done

1. **Created comprehensive KPI queries** (`database/comprehensive_kpi_queries.sql`):
   - KPI 1: Total revenue by store
   - KPI 2: Average transaction value
   - KPI 3: Number of unique products sold
   - KPI 4: Inventory turnover ratio (`total_sold / avg_inventory`)
   - KPI 5: Top 3 categories by sales per store (ROW_NUMBER window function)
   - KPI 6: Market share (store revenue / chain total × 100)
   - KPI 7: Month-over-month trend with LAG()
   - Combined dashboard view query (all core KPIs in one SELECT)

2. **Built full ETL pipeline** (`scripts/etl_pipeline.py`):
   - `DashboardETL` class with Extract → Transform → Load pattern
   - Extract: Runs 5 SQL queries to gather all dashboard data
   - Transform: Handles NULLs, formats currency, computes derived metrics
   - Load CSV: Saves `dashboard_data.csv`, `monthly_trend_data.csv`, `top_categories_data.csv`
   - Load Charts: Combined 2×2 matplotlib dashboard (revenue bars, market share pie, avg txn bar, monthly trends)
   - Load HTML: Generates a complete styled HTML dashboard with:
     - Chain summary cards (total revenue, transactions, units, stores)
     - Individual store performance cards with KPI grids, top categories, stock alerts
     - Full KPI comparison table
     - Top 3 categories table per store
     - Responsive CSS grid layout with professional styling

3. **Generated outputs**:
   - `outputs/dashboard_data.csv` — All KPIs per store
   - `outputs/monthly_trend_data.csv` — Monthly revenue breakdown
   - `outputs/top_categories_data.csv` — Top categories per store
   - `outputs/dashboard.html` — Complete HTML dashboard (no external dependencies)
   - `outputs/charts/dashboard_combined.png` — 2×2 chart grid

### Key Results
- **Chain total revenue**: ₹1,073,345.00
- **Top store**: Banjara Hills (₹225,455 / 21.0% market share)
- **Highest avg transaction**: HITEC City Store (₹634.61)
- **All stores sell 13 products** across 7 categories — equal product diversity

### Strategy & Methodology
- **ETL class pattern**: Clean Extract → Transform → Load separation for repeatability and testability.
- **Self-contained HTML**: Dashboard uses only inline CSS — no external dependencies like Bootstrap or CDN links. Opens in any browser.
- **Defense against NULLs**: `COALESCE()` for nullable manager_name, `NULLIF()` to prevent division by zero in turnover calculation.
- **Multiple output formats**: CSV for further analysis, HTML for business users, PNG for presentations.

### Files Changed
- `database/comprehensive_kpi_queries.sql` — **NEW** — 7 KPI queries + combined view
- `scripts/etl_pipeline.py` — **NEW** — Full ETL pipeline class with HTML dashboard generator
- `outputs/dashboard_data.csv` — **GENERATED**
- `outputs/monthly_trend_data.csv` — **GENERATED**
- `outputs/top_categories_data.csv` — **GENERATED**
- `outputs/dashboard.html` — **GENERATED** — Complete HTML dashboard
- `outputs/charts/dashboard_combined.png` — **GENERATED** — 2×2 combined chart

---


## Phase 6: Documentation & Final Polish

**Date**: 2026-11-29
**Branch**: `phase6/documentation-and-final-polish`

### What was done

1. **Created pipeline architecture documentation** (`documentation/pipeline_architecture.md`):
   - System overview with ASCII architecture diagram
   - Detailed description of all 5 pipeline components (generation, validation, ETL, analysis, database)
   - Data flow diagram showing how data moves through the system
   - File dependency graph
   - Error handling strategy table
   - Full "How to Run" instructions
   - Technology stack summary

2. **Finalized README.md**:
   - Complete project structure with all files listed
   - Quick Start guide (6 steps from clone to dashboard)
   - Phase table with branch names and PR numbers
   - Key results summary (chain revenue, issues found, etc.)
   - Schema diagram
   - Links to all documentation files

3. **Verified end-to-end pipeline**:
   - Ran all 5 scripts in order: generate → load → sales → inventory → dashboard
   - Confirmed all outputs generated correctly
   - Verified all documentation is consistent

### Strategy & Methodology
- **Documentation-as-code**: All docs in markdown, versioned alongside the code.
- **Self-documenting structure**: Directory layout and file names make the project navigable without external guides.
- **Comprehensive README**: Serves as the single entry point — anyone can clone and run in 5 minutes.

### Files Changed
- `documentation/pipeline_architecture.md` — **NEW** — Complete pipeline architecture guide
- `README.md` — **UPDATED** — Comprehensive final README with all phases, results, and instructions

---

## Project Summary

| Metric | Value |
|--------|-------|
| Total phases | 6 |
| Pull requests | 6 (all merged to main) |
| SQL query files | 4 |
| Python scripts | 6 |
| Documentation files | 3 |
| Total queries written | 20+ |
| Data quality issues handled | 225 |
| Charts generated | 8 |
| Output files | 20+ |
