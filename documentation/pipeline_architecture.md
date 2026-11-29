# MegaMart Data Pipeline — Architecture Documentation

## 1. System Overview

The MegaMart Data Pipeline is a complete data engineering solution that consolidates sales, inventory, and supplier data from 5 retail stores into a centralized SQLite database, then produces analytical reports and an interactive dashboard.

```
┌──────────────────────────────────────────────────────────────────────┐
│                    DATA PIPELINE ARCHITECTURE                       │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│   ┌──────────┐    ┌──────────────┐    ┌──────────┐    ┌──────────┐  │
│   │ Raw CSV  │───>│  Validation  │───>│  SQLite  │───>│  Reports │  │
│   │ (data/   │    │  & Cleaning  │    │   DB     │    │  & HTML  │  │
│   │  raw/)   │    │  (Python)    │    │          │    │Dashboard │  │
│   └──────────┘    └──────────────┘    └──────────┘    └──────────┘  │
│                          │                                 │         │
│                   ┌──────▼──────┐              ┌──────────▼───────┐ │
│                   │  Processed  │              │   Charts (PNG)   │ │
│                   │   CSV       │              │   CSV exports    │ │
│                   │ (data/      │              │   (outputs/)     │ │
│                   │  processed/)│              └──────────────────┘ │
│                   └─────────────┘                                   │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. Pipeline Components

### 2.1 Data Generation Layer

**Script**: `scripts/generate_sample_data.py`

Generates realistic sample data for the MegaMart supermarket chain with intentional data quality issues for the ETL pipeline to handle.

| Output File | Records | Description |
|------------|---------|-------------|
| stores.csv | 5 | Store locations |
| products.csv | 14 | Product catalog |
| suppliers.csv | 5 | Vendor info |
| sales_transactions.csv | ~2,004 | Sales fact data |
| inventory.csv | 70 | Stock levels |
| purchase_orders.csv | 300 | Restocking orders |

**Intentional Data Quality Issues**:
1. Duplicate sales records
2. Missing manager_name, contact_person
3. Negative and zero unit prices
4. Future dates (2025) in sales
5. Invalid store_id references (99)
6. Inconsistent phone formats
7. Negative quantities
8. Out-of-stock inventory (qty=0)
9. Pending purchase orders (NULL delivery_date)

### 2.2 Validation Layer

**Script**: `scripts/data_validation.py`

Modular validation library with 7 functions:

| Function | Purpose | Fix Strategy |
|----------|---------|-------------|
| `check_duplicates()` | Composite-key duplicate detection | Remove duplicates |
| `check_missing_values()` | NULL/empty field detection | Keep as NULL or fill default |
| `check_positive_number()` | Price/quantity validation | Absolute value or reject |
| `check_date_range()` | Date boundary enforcement | Reject out-of-range |
| `check_referential_integrity()` | FK validation | Reject orphaned records |
| `normalize_phone()` | Phone format standardization | Strip country codes |
| `validate_total_amount()` | Cross-field calculation check | Recalculate |

### 2.3 ETL Layer

**Script**: `scripts/data_loader.py`

The main data loading pipeline:

```
1. connect_db()          → Open SQLite connection, enable FK enforcement
2. create_schema()       → Execute create_schema.sql
3. load_stores()         → Load dimension table (no FK deps)
4. load_suppliers()      → Load dimension table (no FK deps)
5. load_products()       → Depends on suppliers FK
6. load_sales()          → Depends on stores + products FK
7. load_inventory()      → Depends on stores + products FK
8. load_purchase_orders() → Depends on suppliers FK
9. generate_report()     → Summary statistics and verification
```

**Loading Order**: Dimension tables first (stores, suppliers), then tables with FK dependencies (products → sales → inventory → POs).

**Logging**: Dual output — detailed DEBUG log to `outputs/etl_log.txt`, summary INFO to console.

### 2.4 Analysis Layer

| Script | Problem | Outputs |
|--------|---------|---------|
| `scripts/sales_reporter.py` | Problem 3: Sales Analysis | 6 CSVs, 3 charts, insights report |
| `scripts/inventory_optimizer.py` | Problem 4: Inventory | 6 CSVs, 2 charts, inventory report |
| `scripts/etl_pipeline.py` | Problem 5: Dashboard | 3 CSVs, 1 combined chart, HTML dashboard |

### 2.5 Database Layer

**Database**: SQLite (`database/megamart.db`)

**Schema**: 6 tables in Third Normal Form (3NF)

```
stores ─────────< sales_transactions >──────── products
   │                                              │
   ├─────────────< inventory >────────────────────┤
   │                                              │
   └─────────────< purchase_orders >──── suppliers ┘
```

**Constraints**:
- CHECK: Positive prices, quantities, valid statuses
- FOREIGN KEY: All relationship columns
- UNIQUE: One inventory record per product per store
- NOT NULL: Critical business fields

**Indexes**: 10 indexes on frequently queried columns (store_id, product_id, sale_date, category, etc.)

## 3. Data Flow Diagram

```
Raw CSV Files          Validation & ETL         SQLite Database        Analysis Scripts       Outputs
─────────────          ────────────────         ──────────────         ────────────────       ───────
                       ┌───────────────┐
stores.csv      ───>   │               │   ─>   stores                                      
products.csv    ───>   │  data_loader  │   ─>   products               sales_reporter   ─>  CSV, Charts,
suppliers.csv   ───>   │      .py      │   ─>   suppliers                  .py               Insights
sales.csv       ───>   │               │   ─>   sales_transactions                          
inventory.csv   ───>   │  data_        │   ─>   inventory              inventory_       ─>  CSV, Charts,
purchase.csv    ───>   │  validation   │   ─>   purchase_orders        optimizer.py          Scorecard
                       │      .py      │                                                    
                       └───────────────┘                               etl_pipeline    ─>   Dashboard,
                              │                                            .py              HTML, CSV
                              ▼
                       processed CSVs
                       etl_log.txt
```

## 4. How to Run the Full Pipeline

```bash
# Step 1: Generate sample data
python scripts/generate_sample_data.py

# Step 2: Load data into database (validates + cleans + loads)
python scripts/data_loader.py

# Step 3: Run sales analysis
python scripts/sales_reporter.py

# Step 4: Run inventory analysis
python scripts/inventory_optimizer.py

# Step 5: Generate dashboard
python scripts/etl_pipeline.py

# Step 6: Open dashboard
start outputs/dashboard.html         # Windows
# open outputs/dashboard.html        # macOS
# xdg-open outputs/dashboard.html    # Linux
```

## 5. File Dependencies

```
generate_sample_data.py
    └── writes → data/raw/*.csv

data_loader.py
    ├── reads  → data/raw/*.csv
    ├── reads  → database/create_schema.sql
    ├── uses   → data_validation.py
    ├── writes → database/megamart.db
    ├── writes → data/processed/*.csv
    └── writes → outputs/etl_log.txt

sales_reporter.py
    ├── reads  → database/megamart.db
    └── writes → outputs/q*.csv, charts/*.png, sales_insights.md

inventory_optimizer.py
    ├── reads  → database/megamart.db
    └── writes → outputs/*.csv, charts/*.png, inventory_insights.md

etl_pipeline.py
    ├── reads  → database/megamart.db
    └── writes → outputs/dashboard*.csv, dashboard.html, charts/dashboard_combined.png
```

## 6. Error Handling Strategy

| Layer | Error Type | Handling |
|-------|-----------|----------|
| Validation | Duplicate records | Detect via composite key, remove |
| Validation | Missing values | Keep as NULL (documented) |
| Validation | Invalid prices | Negative → abs(); Zero → reject |
| Validation | Future dates | Reject |
| Validation | Bad FK refs | Reject (cascading) |
| Database | Constraint violation | Catch IntegrityError, log, skip |
| Analysis | Division by zero | NULLIF() in SQL |
| Analysis | Missing matplotlib | Graceful fallback, skip charts |
| Pipeline | Database not found | Clear error message with fix instructions |

## 7. Technology Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| Database | SQLite | 3.x (built-in) |
| Language | Python | 3.10+ |
| Data I/O | csv (stdlib) | Built-in |
| DB Connector | sqlite3 (stdlib) | Built-in |
| Logging | logging (stdlib) | Built-in |
| Charts | matplotlib | 3.x |
| Version Control | Git + GitHub | Latest |
