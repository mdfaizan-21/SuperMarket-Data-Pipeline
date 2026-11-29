"""
MegaMart Sample Data Generator
================================
Generates realistic sample CSV files with intentional data quality issues
for the capstone project.

This script creates sample data that students will use to practice
data cleaning, validation, and ETL processes.

Data Quality Issues Intentionally Included:
  1. Duplicate sales transactions (same data, different IDs)
  2. Missing manager_name in stores (store_id 4 = NULL)
  3. Missing contact_person in suppliers (supplier_id 3 = NULL)
  4. Invalid unit prices (negative and zero values)
  5. Future dates in sales transactions (dates in 2025)
  6. Invalid store_id references (store_id = 99, non-existent)
  7. Inconsistent phone number formats in suppliers
  8. Out-of-stock inventory situations (quantity = 0)
  9. Pending purchase orders (NULL delivery dates)
 10. Negative quantity sold in a few transactions
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path


# ============================================================================
# Configuration
# ============================================================================

STORES = [
    {"id": 1, "name": "HITEC City Store", "location": "HITEC City"},
    {"id": 2, "name": "Banjara Hills Store", "location": "Banjara Hills"},
    {"id": 3, "name": "Ameerpet Store", "location": "Ameerpet"},
    {"id": 4, "name": "Kukatpally Store", "location": "Kukatpally"},
    {"id": 5, "name": "Dilsukhnagar Store", "location": "Dilsukhnagar"}
]

MANAGERS = ["Rajesh Kumar", "Priya Sharma", "Amit Patel", None, "Venkat Reddy"]

CATEGORIES = [
    "Groceries", "Dairy", "Cooking Oil", "Spices", "Beverages",
    "Snacks", "Frozen Foods", "Personal Care", "Cleaning", "Toiletries",
    "Electronics", "Home & Kitchen"
]

PRODUCTS = [
    ("Basmati Rice 5kg", "Groceries", 450.00),
    ("Wheat Flour 1kg", "Groceries", 35.00),
    ("Amul Milk 1L", "Dairy", 55.00),
    ("Paneer 250g", "Dairy", 180.00),
    ("Refined Oil 1L", "Cooking Oil", 185.00),
    ("Mustard Oil 500ml", "Cooking Oil", 120.00),
    ("Turmeric Powder 100g", "Spices", 45.00),
    ("Chili Powder 100g", "Spices", 65.00),
    ("Coca Cola 1.5L", "Beverages", 85.00),
    ("Mineral Water 1L", "Beverages", 25.00),
    ("Lays Chips 40g", "Snacks", 30.00),
    ("Biscuits Mix 200g", "Snacks", 40.00),
    ("Shampoo 200ml", "Personal Care", 120.00),
    ("Soap 125g", "Personal Care", 35.00),
]

SUPPLIERS = [
    ("ABC Wholesale Pvt Ltd", "Arjun Singh", "9000000001"),
    ("XYZ Foods Distribution", "Meera Nair", "9000000002"),
    ("Fresh Produce Co", None, "9000000003"),          # Missing contact_person
    ("Dairy Supplies International", "Kavya Sharma", "9000000004"),
    ("Premium Imports Ltd", "Rohit Verma", "9000000005"),
]


# ============================================================================
# Generator Functions
# ============================================================================

def generate_stores_csv(output_path):
    """Generate stores.csv with intentional issues."""
    print("Generating stores.csv...")

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['store_id', 'store_name', 'location', 'manager_name'])
        writer.writeheader()

        for i, store in enumerate(STORES):
            writer.writerow({
                'store_id': store['id'],
                'store_name': store['name'],
                'location': store['location'],
                'manager_name': MANAGERS[i]  # One is intentionally None
            })

    print(f"  Created stores.csv ({len(STORES)} records)")


def generate_products_csv(output_path):
    """Generate products.csv with price quality issues."""
    print("Generating products.csv...")

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['product_id', 'product_name', 'category', 'unit_price', 'supplier_id'])
        writer.writeheader()

        for idx, (name, category, price) in enumerate(PRODUCTS, start=1001):
            supplier_id = random.randint(1, len(SUPPLIERS))

            # Introduce data quality issues
            if idx == 1005:   # Negative price
                price = -100.00
            elif idx == 1007: # Zero price
                price = 0.00

            writer.writerow({
                'product_id': idx,
                'product_name': name,
                'category': category,
                'unit_price': price,
                'supplier_id': supplier_id
            })

    print(f"  Created products.csv ({len(PRODUCTS)} records, 2 price issues)")


def generate_suppliers_csv(output_path):
    """Generate suppliers.csv with phone format inconsistencies."""
    print("Generating suppliers.csv...")

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['supplier_id', 'supplier_name', 'contact_person', 'phone'])
        writer.writeheader()

        for idx, (name, person, phone) in enumerate(SUPPLIERS, start=1):
            # Introduce format inconsistencies in phone numbers
            if idx == 2:
                phone = "+91-" + phone      # Format: +91-9000000002
            elif idx == 4:
                phone = "91" + phone         # Format: 919000000004

            writer.writerow({
                'supplier_id': idx,
                'supplier_name': name,
                'contact_person': person if person else '',
                'phone': phone
            })

    print(f"  Created suppliers.csv ({len(SUPPLIERS)} records, 1 missing contact, 2 phone format issues)")


def generate_sales_transactions_csv(output_path, num_records=2000):
    """Generate sales_transactions.csv with realistic data and quality issues."""
    print(f"Generating sales_transactions.csv ({num_records} records)...")

    start_date = datetime(2024, 1, 1)
    duplicate_count = 0
    future_count = 0
    invalid_store_count = 0
    negative_qty_count = 0

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'transaction_id', 'store_id', 'product_id', 'quantity_sold',
            'unit_price', 'total_amount', 'sale_date'
        ])
        writer.writeheader()

        for t_id in range(50001, 50001 + num_records):
            store_id = random.randint(1, 5)
            product = random.choice(PRODUCTS)
            product_id = 1001 + PRODUCTS.index(product)
            quantity = random.randint(1, 10)

            # Random date within 2024
            days_offset = random.randint(0, 364)
            sale_date = start_date + timedelta(days=days_offset)

            unit_price = product[2]
            total_amount = quantity * unit_price

            # --- Data Quality Issues ---

            # Issue: Future dates (a few transactions dated in 2025)
            if t_id in (50050, 50200, 50500, 50800, 51200):
                sale_date = datetime(2025, random.randint(1, 6), random.randint(1, 28))
                future_count += 1

            # Issue: Invalid store_id reference (non-existent store)
            if t_id in (50100, 50400, 50900):
                store_id = 99
                invalid_store_count += 1

            # Issue: Negative quantity
            if t_id in (50150, 50650):
                quantity = -2
                total_amount = quantity * unit_price
                negative_qty_count += 1

            writer.writerow({
                'transaction_id': t_id,
                'store_id': store_id,
                'product_id': product_id,
                'quantity_sold': quantity,
                'unit_price': unit_price,
                'total_amount': round(total_amount, 2),
                'sale_date': sale_date.strftime('%Y-%m-%d')
            })

            # Issue: Duplicate records (same data, different transaction_id)
            if t_id % 500 == 0 and duplicate_count < 5:
                writer.writerow({
                    'transaction_id': t_id + 10000,  # Different ID, same data
                    'store_id': store_id,
                    'product_id': product_id,
                    'quantity_sold': quantity,
                    'unit_price': unit_price,
                    'total_amount': round(total_amount, 2),
                    'sale_date': sale_date.strftime('%Y-%m-%d')
                })
                duplicate_count += 1

    total = num_records + duplicate_count
    print(f"  Created sales_transactions.csv ({total} rows total)")
    print(f"    - {duplicate_count} duplicate records")
    print(f"    - {future_count} future dates")
    print(f"    - {invalid_store_count} invalid store references")
    print(f"    - {negative_qty_count} negative quantities")


def generate_inventory_csv(output_path):
    """Generate inventory.csv with stock level variations."""
    print("Generating inventory.csv...")

    records_count = 0
    out_of_stock = 0

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['inventory_id', 'store_id', 'product_id', 'quantity_on_hand'])
        writer.writeheader()

        inv_id = 1
        for store_id in range(1, 6):
            for product_id in range(1001, 1001 + len(PRODUCTS)):
                quantity = random.randint(0, 500)

                # Introduce out-of-stock situations (~10% chance)
                if random.random() < 0.1:
                    quantity = 0
                    out_of_stock += 1

                writer.writerow({
                    'inventory_id': inv_id,
                    'store_id': store_id,
                    'product_id': product_id,
                    'quantity_on_hand': quantity
                })
                inv_id += 1
                records_count += 1

    print(f"  Created inventory.csv ({records_count} records, {out_of_stock} out-of-stock)")


def generate_purchase_orders_csv(output_path, num_orders=300):
    """Generate purchase_orders.csv with delivery status variations."""
    print(f"Generating purchase_orders.csv ({num_orders} records)...")

    start_date = datetime(2024, 1, 1)
    pending_count = 0

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'po_id', 'supplier_id', 'order_date', 'delivery_date'
        ])
        writer.writeheader()

        for po_id in range(70001, 70001 + num_orders):
            supplier_id = random.randint(1, len(SUPPLIERS))

            days_offset = random.randint(0, 364)
            order_date = start_date + timedelta(days=days_offset)

            # Most orders delivered, some pending (no delivery date)
            if random.random() < 0.15:  # 15% pending/cancelled
                delivery_date = ""
                pending_count += 1
            else:
                delivery_days = random.randint(3, 14)
                delivery_date = (order_date + timedelta(days=delivery_days)).strftime('%Y-%m-%d')

            writer.writerow({
                'po_id': po_id,
                'supplier_id': supplier_id,
                'order_date': order_date.strftime('%Y-%m-%d'),
                'delivery_date': delivery_date
            })

    print(f"  Created purchase_orders.csv ({num_orders} records, {pending_count} pending)")


# ============================================================================
# Main
# ============================================================================

def main():
    """Generate all sample CSV files."""
    print("\n" + "=" * 60)
    print("  MegaMart Sample Data Generator")
    print("=" * 60 + "\n")

    # Create output directory
    output_dir = Path('data/raw')
    output_dir.mkdir(parents=True, exist_ok=True)

    # Set seed for reproducibility
    random.seed(42)

    # Generate all CSV files
    generate_stores_csv(output_dir / 'stores.csv')
    generate_products_csv(output_dir / 'products.csv')
    generate_suppliers_csv(output_dir / 'suppliers.csv')
    generate_sales_transactions_csv(output_dir / 'sales_transactions.csv', num_records=2000)
    generate_inventory_csv(output_dir / 'inventory.csv')
    generate_purchase_orders_csv(output_dir / 'purchase_orders.csv', num_orders=300)

    # Summary
    print("\n" + "=" * 60)
    print("  Data generation complete!")
    print("=" * 60)
    print("\nGenerated files:")
    for csv_file in sorted(output_dir.glob('*.csv')):
        size = csv_file.stat().st_size
        with open(csv_file) as f:
            line_count = sum(1 for _ in f) - 1  # Subtract header
        print(f"  {csv_file.name:35s} {line_count:>6} rows  ({size:>8,} bytes)")

    print("\nData Quality Issues Included:")
    print("  1. Duplicate sales transactions (5 duplicates)")
    print("  2. Missing manager_name in stores (store_id 4)")
    print("  3. Missing contact_person in suppliers (supplier_id 3)")
    print("  4. Invalid prices: negative (-100) and zero (0)")
    print("  5. Future dates in sales (5 transactions in 2025)")
    print("  6. Invalid store_id references (3 transactions with store_id=99)")
    print("  7. Inconsistent phone formats in suppliers")
    print("  8. Out-of-stock inventory (~10% of records)")
    print("  9. Pending purchase orders (~15% with NULL delivery)")
    print(" 10. Negative quantities in sales (2 transactions)")


if __name__ == '__main__':
    main()
