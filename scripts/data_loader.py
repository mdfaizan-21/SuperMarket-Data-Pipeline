"""
MegaMart Data Loader (ETL Pipeline)
=====================================
Extracts data from raw CSV files, validates and cleans it using the
data_validation module, and loads it into the SQLite database.

Usage:
    python scripts/data_loader.py

Pipeline Steps:
    1. Create/reset the database schema
    2. Load reference tables first (stores, suppliers) — no FK deps
    3. Load products (depends on suppliers)
    4. Load sales_transactions (depends on stores, products)
    5. Load inventory (depends on stores, products)
    6. Load purchase_orders (depends on suppliers)
    7. Save cleaned data to data/processed/
    8. Generate data quality report
"""

import csv
import sqlite3
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

# Add scripts directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data_validation import (
    check_duplicates,
    check_missing_values,
    check_positive_number,
    check_date_range,
    check_referential_integrity,
    normalize_phone,
    validate_total_amount,
    summarize_issues,
)


# ============================================================================
# Configuration
# ============================================================================

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = BASE_DIR / 'data' / 'raw'
PROCESSED_DATA_DIR = BASE_DIR / 'data' / 'processed'
DB_PATH = BASE_DIR / 'database' / 'megamart.db'
SCHEMA_PATH = BASE_DIR / 'database' / 'create_schema.sql'
LOG_PATH = BASE_DIR / 'outputs' / 'etl_log.txt'

# Valid date range for the dataset
DATE_MIN = '2024-01-01'
DATE_MAX = '2024-12-31'


# ============================================================================
# Logging Setup
# ============================================================================

def setup_logging():
    """Configure logging to both file and console."""
    os.makedirs(LOG_PATH.parent, exist_ok=True)

    logger = logging.getLogger('MegaMartETL')
    logger.setLevel(logging.DEBUG)

    # File handler — detailed log
    fh = logging.FileHandler(LOG_PATH, mode='w', encoding='utf-8')
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    ))

    # Console handler — summary
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(logging.Formatter('%(levelname)-8s | %(message)s'))

    logger.addHandler(fh)
    logger.addHandler(ch)

    return logger


# ============================================================================
# Helper Functions
# ============================================================================

def read_csv(filepath):
    """Read a CSV file and return a list of dictionaries."""
    with open(filepath, 'r', newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        return list(reader)


def save_processed_csv(rows, filepath, fieldnames):
    """Save cleaned rows to a processed CSV file."""
    os.makedirs(filepath.parent, exist_ok=True)
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def log_issues(logger, issues, table_name):
    """Log all issues found for a table."""
    if not issues:
        logger.info(f"  No data quality issues found in {table_name}")
        return

    logger.info(f"  Found {len(issues)} issue(s) in {table_name}:")
    for issue in issues:
        logger.debug(
            f"    Row {issue['row']:>5} | {issue['issue_type']:<22} | "
            f"{issue['field']:<18} | {issue['description']} | Action: {issue['action']}"
        )


# ============================================================================
# ETL Pipeline Class
# ============================================================================

class MegaMartETL:
    """Main ETL pipeline for the MegaMart supermarket data."""

    def __init__(self, logger):
        self.logger = logger
        self.conn = None
        self.all_issues = []

        # Reference ID sets (populated during loading for FK validation)
        self.valid_store_ids = set()
        self.valid_product_ids = set()
        self.valid_supplier_ids = set()

        # Statistics
        self.stats = {}

    # ------------------------------------------------------------------
    # Database Management
    # ------------------------------------------------------------------

    def connect_db(self):
        """Create/connect to SQLite database."""
        os.makedirs(DB_PATH.parent, exist_ok=True)
        self.conn = sqlite3.connect(str(DB_PATH))
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.logger.info(f"Connected to database: {DB_PATH}")

    def create_schema(self):
        """Execute the schema creation script."""
        with open(SCHEMA_PATH, 'r') as f:
            schema_sql = f.read()
        self.conn.executescript(schema_sql)
        self.logger.info("Database schema created successfully")

    def close_db(self):
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            self.logger.info("Database connection closed")

    # ------------------------------------------------------------------
    # Table Loaders
    # ------------------------------------------------------------------

    def load_stores(self):
        """Load and validate stores data."""
        table = 'stores'
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Loading: {table}")
        self.logger.info(f"{'='*60}")

        # Extract
        rows = read_csv(RAW_DATA_DIR / 'stores.csv')
        self.logger.info(f"  Read {len(rows)} rows from stores.csv")

        # Validate
        all_issues = []

        # Check missing manager_name (expected, keep as NULL)
        rows, issues = check_missing_values(rows, 'manager_name', table, required=False)
        all_issues.extend(issues)

        log_issues(self.logger, all_issues, table)
        self.all_issues.extend(all_issues)

        # Load
        for row in rows:
            self.conn.execute(
                "INSERT INTO stores (store_id, store_name, location, manager_name) VALUES (?, ?, ?, ?)",
                (int(row['store_id']), row['store_name'], row['location'],
                 row['manager_name'] if row['manager_name'] else None)
            )
            self.valid_store_ids.add(int(row['store_id']))

        self.conn.commit()
        self.stats[table] = {'loaded': len(rows), 'rejected': 0, 'issues': len(all_issues)}
        self.logger.info(f"  Loaded {len(rows)} stores into database")

        # Save processed
        save_processed_csv(rows, PROCESSED_DATA_DIR / 'stores.csv',
                           ['store_id', 'store_name', 'location', 'manager_name'])

    def load_suppliers(self):
        """Load and validate suppliers data."""
        table = 'suppliers'
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Loading: {table}")
        self.logger.info(f"{'='*60}")

        # Extract
        rows = read_csv(RAW_DATA_DIR / 'suppliers.csv')
        self.logger.info(f"  Read {len(rows)} rows from suppliers.csv")

        # Validate
        all_issues = []

        # Check missing contact_person
        rows, issues = check_missing_values(rows, 'contact_person', table, required=False)
        all_issues.extend(issues)

        # Normalize phone numbers
        rows, issues = normalize_phone(rows, 'phone', table)
        all_issues.extend(issues)

        log_issues(self.logger, all_issues, table)
        self.all_issues.extend(all_issues)

        # Load
        for row in rows:
            self.conn.execute(
                "INSERT INTO suppliers (supplier_id, supplier_name, contact_person, phone) VALUES (?, ?, ?, ?)",
                (int(row['supplier_id']), row['supplier_name'],
                 row['contact_person'] if row['contact_person'] else None,
                 row['phone'])
            )
            self.valid_supplier_ids.add(int(row['supplier_id']))

        self.conn.commit()
        self.stats[table] = {'loaded': len(rows), 'rejected': 0, 'issues': len(all_issues)}
        self.logger.info(f"  Loaded {len(rows)} suppliers into database")

        # Save processed
        save_processed_csv(rows, PROCESSED_DATA_DIR / 'suppliers.csv',
                           ['supplier_id', 'supplier_name', 'contact_person', 'phone'])

    def load_products(self):
        """Load and validate products data."""
        table = 'products'
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Loading: {table}")
        self.logger.info(f"{'='*60}")

        # Extract
        rows = read_csv(RAW_DATA_DIR / 'products.csv')
        self.logger.info(f"  Read {len(rows)} rows from products.csv")

        # Validate
        all_issues = []

        # Check positive prices (fix negatives with absolute, reject zeros)
        rows, rejected, issues = check_positive_number(rows, 'unit_price', table, fix_strategy='absolute')
        all_issues.extend(issues)
        rejected_count = len(rejected)

        # Check supplier FK reference
        rows, fk_rejected, issues = check_referential_integrity(
            rows, 'supplier_id', self.valid_supplier_ids, table
        )
        all_issues.extend(issues)
        rejected_count += len(fk_rejected)

        log_issues(self.logger, all_issues, table)
        self.all_issues.extend(all_issues)

        # Load
        loaded = 0
        for row in rows:
            try:
                self.conn.execute(
                    "INSERT INTO products (product_id, product_name, category, unit_price, supplier_id) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (int(row['product_id']), row['product_name'], row['category'],
                     float(row['unit_price']), int(row['supplier_id']))
                )
                self.valid_product_ids.add(int(row['product_id']))
                loaded += 1
            except sqlite3.IntegrityError as e:
                self.logger.warning(f"  DB constraint violation for product {row['product_id']}: {e}")
                rejected_count += 1

        self.conn.commit()
        self.stats[table] = {'loaded': loaded, 'rejected': rejected_count, 'issues': len(all_issues)}
        self.logger.info(f"  Loaded {loaded} products, rejected {rejected_count}")

        # Save processed
        save_processed_csv(rows, PROCESSED_DATA_DIR / 'products.csv',
                           ['product_id', 'product_name', 'category', 'unit_price', 'supplier_id'])

    def load_sales_transactions(self):
        """Load and validate sales transactions data."""
        table = 'sales_transactions'
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Loading: {table}")
        self.logger.info(f"{'='*60}")

        # Extract
        rows = read_csv(RAW_DATA_DIR / 'sales_transactions.csv')
        self.logger.info(f"  Read {len(rows)} rows from sales_transactions.csv")

        all_issues = []
        total_rejected = 0

        # 1. Remove duplicates (same store, product, quantity, date = likely duplicate)
        rows, duplicates, issues = check_duplicates(
            rows,
            key_fields=['store_id', 'product_id', 'quantity_sold', 'unit_price', 'sale_date'],
            table_name=table
        )
        all_issues.extend(issues)
        total_rejected += len(duplicates)

        # 2. Check for future dates
        rows, date_rejected, issues = check_date_range(
            rows, 'sale_date', table, min_date=DATE_MIN, max_date=DATE_MAX
        )
        all_issues.extend(issues)
        total_rejected += len(date_rejected)

        # 3. Check store_id referential integrity
        rows, fk_rejected, issues = check_referential_integrity(
            rows, 'store_id', self.valid_store_ids, table
        )
        all_issues.extend(issues)
        total_rejected += len(fk_rejected)

        # 4. Check product_id referential integrity
        rows, fk_rejected, issues = check_referential_integrity(
            rows, 'product_id', self.valid_product_ids, table
        )
        all_issues.extend(issues)
        total_rejected += len(fk_rejected)

        # 5. Check positive quantities
        rows, qty_rejected, issues = check_positive_number(
            rows, 'quantity_sold', table, fix_strategy='reject'
        )
        all_issues.extend(issues)
        total_rejected += len(qty_rejected)

        # 6. Check positive unit prices
        rows, price_rejected, issues = check_positive_number(
            rows, 'unit_price', table, fix_strategy='absolute'
        )
        all_issues.extend(issues)
        total_rejected += len(price_rejected)

        # 7. Validate total_amount calculation
        rows, issues = validate_total_amount(
            rows, 'quantity_sold', 'unit_price', 'total_amount', table
        )
        all_issues.extend(issues)

        log_issues(self.logger, all_issues, table)
        self.all_issues.extend(all_issues)

        # Load
        loaded = 0
        load_errors = 0
        for row in rows:
            try:
                self.conn.execute(
                    "INSERT INTO sales_transactions "
                    "(transaction_id, store_id, product_id, quantity_sold, unit_price, total_amount, sale_date) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (int(row['transaction_id']), int(row['store_id']), int(row['product_id']),
                     int(row['quantity_sold']), float(row['unit_price']),
                     float(row['total_amount']), row['sale_date'])
                )
                loaded += 1
            except sqlite3.IntegrityError as e:
                self.logger.debug(f"  DB error for txn {row['transaction_id']}: {e}")
                load_errors += 1

        self.conn.commit()
        total_rejected += load_errors
        self.stats[table] = {'loaded': loaded, 'rejected': total_rejected, 'issues': len(all_issues)}
        self.logger.info(f"  Loaded {loaded} transactions, rejected {total_rejected}")

        # Save processed
        save_processed_csv(rows, PROCESSED_DATA_DIR / 'sales_transactions.csv',
                           ['transaction_id', 'store_id', 'product_id', 'quantity_sold',
                            'unit_price', 'total_amount', 'sale_date'])

    def load_inventory(self):
        """Load and validate inventory data."""
        table = 'inventory'
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Loading: {table}")
        self.logger.info(f"{'='*60}")

        # Extract
        rows = read_csv(RAW_DATA_DIR / 'inventory.csv')
        self.logger.info(f"  Read {len(rows)} rows from inventory.csv")

        all_issues = []
        total_rejected = 0

        # Check store_id FK
        rows, fk_rejected, issues = check_referential_integrity(
            rows, 'store_id', self.valid_store_ids, table
        )
        all_issues.extend(issues)
        total_rejected += len(fk_rejected)

        # Check product_id FK
        rows, fk_rejected, issues = check_referential_integrity(
            rows, 'product_id', self.valid_product_ids, table
        )
        all_issues.extend(issues)
        total_rejected += len(fk_rejected)

        log_issues(self.logger, all_issues, table)
        self.all_issues.extend(all_issues)

        # Load
        loaded = 0
        load_errors = 0
        for row in rows:
            try:
                self.conn.execute(
                    "INSERT INTO inventory (inventory_id, store_id, product_id, quantity_on_hand) "
                    "VALUES (?, ?, ?, ?)",
                    (int(row['inventory_id']), int(row['store_id']),
                     int(row['product_id']), int(row['quantity_on_hand']))
                )
                loaded += 1
            except sqlite3.IntegrityError as e:
                self.logger.debug(f"  DB error for inventory {row['inventory_id']}: {e}")
                load_errors += 1

        self.conn.commit()
        total_rejected += load_errors
        self.stats[table] = {'loaded': loaded, 'rejected': total_rejected, 'issues': len(all_issues)}
        self.logger.info(f"  Loaded {loaded} inventory records, rejected {total_rejected}")

        # Save processed
        save_processed_csv(rows, PROCESSED_DATA_DIR / 'inventory.csv',
                           ['inventory_id', 'store_id', 'product_id', 'quantity_on_hand'])

    def load_purchase_orders(self):
        """Load and validate purchase orders data."""
        table = 'purchase_orders'
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Loading: {table}")
        self.logger.info(f"{'='*60}")

        # Extract
        rows = read_csv(RAW_DATA_DIR / 'purchase_orders.csv')
        self.logger.info(f"  Read {len(rows)} rows from purchase_orders.csv")

        all_issues = []
        total_rejected = 0

        # Check supplier_id FK
        rows, fk_rejected, issues = check_referential_integrity(
            rows, 'supplier_id', self.valid_supplier_ids, table
        )
        all_issues.extend(issues)
        total_rejected += len(fk_rejected)

        # Check order_date range
        rows, date_rejected, issues = check_date_range(
            rows, 'order_date', table, min_date=DATE_MIN, max_date=DATE_MAX
        )
        all_issues.extend(issues)
        total_rejected += len(date_rejected)

        # Note: delivery_date can be NULL (pending orders) — no rejection for empty

        # Flag missing delivery_date as informational
        rows, issues = check_missing_values(rows, 'delivery_date', table, required=False)
        all_issues.extend(issues)

        log_issues(self.logger, all_issues, table)
        self.all_issues.extend(all_issues)

        # Load
        loaded = 0
        load_errors = 0
        for row in rows:
            try:
                delivery_date = row['delivery_date'] if row['delivery_date'].strip() else None
                self.conn.execute(
                    "INSERT INTO purchase_orders (po_id, supplier_id, order_date, delivery_date) "
                    "VALUES (?, ?, ?, ?)",
                    (int(row['po_id']), int(row['supplier_id']),
                     row['order_date'], delivery_date)
                )
                loaded += 1
            except sqlite3.IntegrityError as e:
                self.logger.debug(f"  DB error for PO {row['po_id']}: {e}")
                load_errors += 1

        self.conn.commit()
        total_rejected += load_errors
        self.stats[table] = {'loaded': loaded, 'rejected': total_rejected, 'issues': len(all_issues)}
        self.logger.info(f"  Loaded {loaded} purchase orders, rejected {total_rejected}")

        # Save processed
        save_processed_csv(rows, PROCESSED_DATA_DIR / 'purchase_orders.csv',
                           ['po_id', 'supplier_id', 'order_date', 'delivery_date'])

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def generate_report(self):
        """Generate a summary report of the ETL run."""
        self.logger.info(f"\n{'='*60}")
        self.logger.info("ETL PIPELINE SUMMARY")
        self.logger.info(f"{'='*60}")

        total_loaded = 0
        total_rejected = 0
        total_issues = 0

        self.logger.info(f"\n  {'Table':<25} {'Loaded':>8} {'Rejected':>10} {'Issues':>8}")
        self.logger.info(f"  {'-'*25} {'-'*8} {'-'*10} {'-'*8}")

        for table, stat in self.stats.items():
            self.logger.info(
                f"  {table:<25} {stat['loaded']:>8} {stat['rejected']:>10} {stat['issues']:>8}"
            )
            total_loaded += stat['loaded']
            total_rejected += stat['rejected']
            total_issues += stat['issues']

        self.logger.info(f"  {'-'*25} {'-'*8} {'-'*10} {'-'*8}")
        self.logger.info(
            f"  {'TOTAL':<25} {total_loaded:>8} {total_rejected:>10} {total_issues:>8}"
        )

        # Issue breakdown
        summary = summarize_issues(self.all_issues)
        self.logger.info(f"\n  Issues by Type:")
        for issue_type, count in sorted(summary['by_type'].items()):
            self.logger.info(f"    {issue_type:<25} {count:>5}")

        # Database verification
        self.logger.info(f"\n  Database Verification (row counts):")
        for table_name in ['stores', 'suppliers', 'products', 'sales_transactions', 'inventory', 'purchase_orders']:
            cursor = self.conn.execute(f"SELECT COUNT(*) FROM {table_name}")
            count = cursor.fetchone()[0]
            self.logger.info(f"    {table_name:<25} {count:>8} rows")

        self.logger.info(f"\n  Database file: {DB_PATH}")
        self.logger.info(f"  Log file: {LOG_PATH}")
        self.logger.info(f"\n{'='*60}")
        self.logger.info("ETL Pipeline completed successfully!")
        self.logger.info(f"{'='*60}\n")

        return {
            'total_loaded': total_loaded,
            'total_rejected': total_rejected,
            'total_issues': total_issues,
            'stats': self.stats,
            'summary': summary
        }

    # ------------------------------------------------------------------
    # Main Runner
    # ------------------------------------------------------------------

    def run(self):
        """Execute the full ETL pipeline."""
        self.logger.info("=" * 60)
        self.logger.info("MegaMart ETL Pipeline - Starting")
        self.logger.info(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info("=" * 60)

        try:
            # Step 1: Connect & create schema
            self.connect_db()
            self.create_schema()

            # Step 2: Load reference tables (no FK dependencies)
            self.load_stores()
            self.load_suppliers()

            # Step 3: Load tables with FK dependencies
            self.load_products()          # depends on suppliers
            self.load_sales_transactions()  # depends on stores, products
            self.load_inventory()          # depends on stores, products
            self.load_purchase_orders()    # depends on suppliers

            # Step 4: Generate report
            report = self.generate_report()

            return report

        except Exception as e:
            self.logger.error(f"ETL Pipeline failed: {e}", exc_info=True)
            raise

        finally:
            self.close_db()


# ============================================================================
# Entry Point
# ============================================================================

if __name__ == '__main__':
    logger = setup_logging()
    etl = MegaMartETL(logger)
    report = etl.run()
