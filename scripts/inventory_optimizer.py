"""
MegaMart Inventory Optimizer
===============================
Analyzes inventory levels, sales velocity, and supplier performance to
generate actionable reorder recommendations and supplier scorecards.

Usage:
    python scripts/inventory_optimizer.py

Outputs:
    outputs/low_stock_alert.csv
    outputs/sales_velocity.csv
    outputs/overstock_candidates.csv
    outputs/supplier_performance.csv
    outputs/supplier_scorecard.csv
    outputs/reorder_recommendations.csv
    outputs/charts/inventory_status.png
    outputs/charts/supplier_scorecard.png
    outputs/inventory_insights.md
"""

import sqlite3
import csv
import os
from pathlib import Path

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False
    print("WARNING: matplotlib not installed. Charts will be skipped.")


# ============================================================================
# Configuration
# ============================================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / 'database' / 'megamart.db'
OUTPUT_DIR = BASE_DIR / 'outputs'
CHART_DIR = OUTPUT_DIR / 'charts'

SAFETY_STOCK_DAYS = 3   # Days of safety stock buffer
DEFAULT_LEAD_TIME = 7   # Default lead time if no delivery data
ON_TIME_THRESHOLD = 7   # Days: delivery within this = "on time"


# ============================================================================
# SQL Queries
# ============================================================================

SQL_LOW_STOCK = """
    SELECT s.store_name, s.location, p.product_name, p.category,
           i.quantity_on_hand,
           CASE
               WHEN i.quantity_on_hand = 0 THEN 'OUT OF STOCK'
               WHEN i.quantity_on_hand < 20 THEN 'CRITICAL'
               WHEN i.quantity_on_hand < 50 THEN 'LOW'
           END AS stock_status
    FROM inventory i
    JOIN stores s ON i.store_id = s.store_id
    JOIN products p ON i.product_id = p.product_id
    WHERE i.quantity_on_hand < 50
    ORDER BY i.quantity_on_hand ASC
"""

SQL_SALES_VELOCITY = """
    SELECT p.product_id, p.product_name, p.category,
           SUM(st.quantity_sold) AS total_units_sold,
           COUNT(DISTINCT st.sale_date) AS active_days,
           ROUND(CAST(SUM(st.quantity_sold) AS FLOAT) /
                 NULLIF(COUNT(DISTINCT st.sale_date), 0), 2) AS units_per_active_day,
           ROUND(CAST(SUM(st.quantity_sold) AS FLOAT) / 365.0, 2) AS avg_daily_velocity
    FROM sales_transactions st
    JOIN products p ON st.product_id = p.product_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY p.product_id
    ORDER BY avg_daily_velocity DESC
"""

SQL_OVERSTOCK = """
    SELECT s.store_name, p.product_name, p.category,
           i.quantity_on_hand,
           COALESCE(sales.total_sold, 0) AS total_sold,
           CASE
               WHEN COALESCE(sales.total_sold, 0) = 0 THEN 'NO SALES'
               ELSE CAST(ROUND(
                   CAST(i.quantity_on_hand AS FLOAT) /
                   (CAST(sales.total_sold AS FLOAT) / 365.0), 0
               ) AS INTEGER)
           END AS days_of_stock
    FROM inventory i
    JOIN stores s ON i.store_id = s.store_id
    JOIN products p ON i.product_id = p.product_id
    LEFT JOIN (
        SELECT store_id, product_id, SUM(quantity_sold) AS total_sold
        FROM sales_transactions
        WHERE sale_date BETWEEN '2024-01-01' AND '2024-12-31'
        GROUP BY store_id, product_id
    ) sales ON sales.store_id = i.store_id AND sales.product_id = i.product_id
    WHERE i.quantity_on_hand > 300 OR COALESCE(sales.total_sold, 0) < 20
    ORDER BY i.quantity_on_hand DESC
"""

SQL_SUPPLIER_PERFORMANCE = """
    SELECT sup.supplier_id, sup.supplier_name, sup.contact_person,
           COUNT(po.po_id) AS total_orders,
           SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END) AS delivered,
           SUM(CASE WHEN po.delivery_date IS NULL THEN 1 ELSE 0 END) AS pending,
           ROUND(AVG(CASE WHEN po.delivery_date IS NOT NULL
                     THEN julianday(po.delivery_date) - julianday(po.order_date) END), 1) AS avg_days,
           MIN(CASE WHEN po.delivery_date IS NOT NULL
               THEN CAST(julianday(po.delivery_date) - julianday(po.order_date) AS INTEGER) END) AS min_days,
           MAX(CASE WHEN po.delivery_date IS NOT NULL
               THEN CAST(julianday(po.delivery_date) - julianday(po.order_date) AS INTEGER) END) AS max_days
    FROM suppliers sup
    LEFT JOIN purchase_orders po ON sup.supplier_id = po.supplier_id
    GROUP BY sup.supplier_id
    ORDER BY avg_days
"""

SQL_SUPPLIER_RELIABILITY = """
    SELECT sup.supplier_id, sup.supplier_name,
           COUNT(po.po_id) AS total_orders,
           SUM(CASE WHEN po.delivery_date IS NOT NULL
                    AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
               THEN 1 ELSE 0 END) AS on_time,
           SUM(CASE WHEN po.delivery_date IS NOT NULL
                    AND (julianday(po.delivery_date) - julianday(po.order_date)) > 7
               THEN 1 ELSE 0 END) AS late,
           SUM(CASE WHEN po.delivery_date IS NULL THEN 1 ELSE 0 END) AS pending,
           ROUND(100.0 * SUM(CASE WHEN po.delivery_date IS NOT NULL
                                  AND (julianday(po.delivery_date) - julianday(po.order_date)) <= 7
                             THEN 1 ELSE 0 END)
                 / NULLIF(SUM(CASE WHEN po.delivery_date IS NOT NULL THEN 1 ELSE 0 END), 0), 1) AS on_time_pct
    FROM suppliers sup
    LEFT JOIN purchase_orders po ON sup.supplier_id = po.supplier_id
    GROUP BY sup.supplier_id
    ORDER BY on_time_pct DESC
"""

SQL_REORDER_ANALYSIS = """
    WITH daily_sales AS (
        SELECT st.store_id, st.product_id,
               ROUND(CAST(SUM(st.quantity_sold) AS FLOAT) / 365.0, 2) AS avg_daily_sales
        FROM sales_transactions st
        WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
        GROUP BY st.store_id, st.product_id
    ),
    supplier_lead AS (
        SELECT p.product_id,
               COALESCE(AVG(CASE WHEN po.delivery_date IS NOT NULL
                            THEN julianday(po.delivery_date) - julianday(po.order_date) END), 7) AS lead_time
        FROM products p
        LEFT JOIN purchase_orders po ON po.supplier_id = p.supplier_id
        GROUP BY p.product_id
    )
    SELECT s.store_name, p.product_name, p.category,
           i.quantity_on_hand,
           ds.avg_daily_sales,
           ROUND(sl.lead_time, 1) AS lead_time_days,
           ROUND(ds.avg_daily_sales * sl.lead_time + ds.avg_daily_sales * 3, 0) AS reorder_point,
           CASE WHEN i.quantity_on_hand <= ROUND(ds.avg_daily_sales * sl.lead_time + ds.avg_daily_sales * 3, 0)
                THEN 'REORDER NOW' ELSE 'OK'
           END AS action
    FROM inventory i
    JOIN stores s ON i.store_id = s.store_id
    JOIN products p ON i.product_id = p.product_id
    JOIN daily_sales ds ON ds.store_id = i.store_id AND ds.product_id = i.product_id
    JOIN supplier_lead sl ON sl.product_id = i.product_id
    ORDER BY action DESC, i.quantity_on_hand ASC
"""


# ============================================================================
# Helpers
# ============================================================================

def run_query(conn, sql):
    cursor = conn.execute(sql)
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    return rows, columns


def save_csv(rows, columns, filepath):
    os.makedirs(filepath.parent, exist_ok=True)
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)


def print_table(rows, columns, title="", max_rows=15):
    if title:
        print(f"\n{'='*70}")
        print(f"  {title}")
        print(f"{'='*70}")
    widths = [max(len(str(c)), max((len(str(r[i] if r[i] is not None else 'NULL')) for r in rows), default=4))
              for i, c in enumerate(columns)]
    widths = [min(w, 22) for w in widths]
    header = " | ".join(str(c)[:w].ljust(w) for c, w in zip(columns, widths))
    print(f"  {header}")
    print(f"  {'-+-'.join('-'*w for w in widths)}")
    for row in rows[:max_rows]:
        line = " | ".join(str(v if v is not None else 'NULL')[:w].ljust(w) for v, w in zip(row, widths))
        print(f"  {line}")
    if len(rows) > max_rows:
        print(f"  ... and {len(rows) - max_rows} more rows")


# ============================================================================
# Charts
# ============================================================================

def create_inventory_status_chart(reorder_rows):
    """Pie chart of inventory status (OK vs REORDER NOW)."""
    if not HAS_MATPLOTLIB:
        return
    os.makedirs(CHART_DIR, exist_ok=True)

    ok_count = sum(1 for r in reorder_rows if r[7] == 'OK')
    reorder_count = sum(1 for r in reorder_rows if r[7] == 'REORDER NOW')

    fig, ax = plt.subplots(figsize=(8, 6))
    sizes = [ok_count, reorder_count]
    labels = [f'OK ({ok_count})', f'REORDER NOW ({reorder_count})']
    colors = ['#4CAF50', '#F44336']
    explode = (0, 0.08)

    ax.pie(sizes, explode=explode, labels=labels, colors=colors,
           autopct='%1.1f%%', shadow=True, startangle=90,
           textprops={'fontsize': 12})
    ax.set_title('Inventory Status: Product-Store Combinations',
                 fontsize=14, fontweight='bold', pad=20)
    plt.tight_layout()
    plt.savefig(CHART_DIR / 'inventory_status.png', dpi=150)
    plt.close()
    print("  Chart saved: charts/inventory_status.png")


def create_supplier_scorecard_chart(reliability_rows):
    """Bar chart of supplier on-time delivery rates."""
    if not HAS_MATPLOTLIB:
        return
    os.makedirs(CHART_DIR, exist_ok=True)

    names = [r[1][:20] for r in reliability_rows]
    pcts = [r[6] if r[6] is not None else 0 for r in reliability_rows]

    fig, ax = plt.subplots(figsize=(10, 5))
    colors = ['#4CAF50' if p >= 60 else '#FF9800' if p >= 40 else '#F44336' for p in pcts]
    bars = ax.bar(names, pcts, color=colors, edgecolor='white', linewidth=1.2)

    for bar, pct in zip(bars, pcts):
        ax.text(bar.get_x() + bar.get_width()/2., bar.get_height() + 1,
                f'{pct:.0f}%', ha='center', va='bottom', fontweight='bold', fontsize=10)

    ax.set_title('Supplier On-Time Delivery Rate (≤7 days)', fontsize=14, fontweight='bold', pad=15)
    ax.set_ylabel('On-Time %', fontsize=11)
    ax.set_ylim(0, 110)
    ax.axhline(y=60, color='gray', linestyle='--', alpha=0.5, label='Target (60%)')
    ax.legend(fontsize=9)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.xticks(rotation=15, ha='right', fontsize=9)
    plt.tight_layout()
    plt.savefig(CHART_DIR / 'supplier_scorecard.png', dpi=150)
    plt.close()
    print("  Chart saved: charts/supplier_scorecard.png")


# ============================================================================
# Insights Report
# ============================================================================

def generate_inventory_report(results):
    lines = []
    lines.append("# MegaMart Inventory Optimization Report\n")
    lines.append("---\n")

    # Low stock summary
    low = results['low_stock']
    if low['rows']:
        out_of_stock = [r for r in low['rows'] if r[5] == 'OUT OF STOCK']
        critical = [r for r in low['rows'] if r[5] == 'CRITICAL']
        low_items = [r for r in low['rows'] if r[5] == 'LOW']

        lines.append("## 1. Stock Alert Summary\n")
        lines.append(f"| Status | Count |")
        lines.append(f"| --- | --- |")
        lines.append(f"| 🔴 OUT OF STOCK | {len(out_of_stock)} |")
        lines.append(f"| 🟠 CRITICAL (<20 units) | {len(critical)} |")
        lines.append(f"| 🟡 LOW (<50 units) | {len(low_items)} |")
        lines.append(f"| **Total alerts** | **{len(low['rows'])}** |\n")

        if out_of_stock:
            lines.append("### Out of Stock Items\n")
            lines.append("| Store | Product | Category |")
            lines.append("| --- | --- | --- |")
            for r in out_of_stock:
                lines.append(f"| {r[0]} | {r[2]} | {r[3]} |")
            lines.append("")

    # Sales velocity
    vel = results['velocity']
    if vel['rows']:
        lines.append("## 2. Sales Velocity Rankings\n")
        lines.append("| Product | Category | Total Sold | Daily Velocity |")
        lines.append("| --- | --- | --- | --- |")
        for r in vel['rows'][:5]:
            lines.append(f"| {r[1]} | {r[2]} | {r[3]:,} | {r[6]} units/day |")
        lines.append(f"\n**Fastest mover**: {vel['rows'][0][1]} at {vel['rows'][0][6]} units/day.\n")

    # Supplier scorecard
    rel = results['reliability']
    if rel['rows']:
        lines.append("## 3. Supplier Scorecard\n")
        lines.append("| Supplier | Total Orders | On-Time | Late | Pending | On-Time % |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for r in rel['rows']:
            pct = f"{r[6]:.1f}%" if r[6] is not None else "N/A"
            lines.append(f"| {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {pct} |")
        lines.append("")

    # Reorder recommendations
    reorder = results['reorder']
    if reorder['rows']:
        needs_reorder = [r for r in reorder['rows'] if r[7] == 'REORDER NOW']
        lines.append("## 4. Reorder Recommendations\n")
        lines.append(f"**{len(needs_reorder)}** out of {len(reorder['rows'])} product-store combinations need reordering.\n")

        if needs_reorder:
            lines.append("### Items Needing Immediate Reorder\n")
            lines.append("| Store | Product | On Hand | Daily Sales | Lead Time | Reorder Point |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for r in needs_reorder[:20]:
                lines.append(f"| {r[0]} | {r[1]} | {r[3]} | {r[4]} | {r[5]} days | {int(r[6])} |")
            if len(needs_reorder) > 20:
                lines.append(f"\n*... and {len(needs_reorder) - 20} more items*\n")

    lines.append("\n## 5. Recommendations\n")
    lines.append("1. **Immediate restock**: Place urgent orders for all OUT OF STOCK items")
    lines.append("2. **Set up automatic reorder triggers** at the computed reorder points")
    lines.append("3. **Review overstock items**: Consider markdowns or transfers between stores")
    lines.append("4. **Supplier improvement**: Work with low on-time suppliers to improve lead times")
    lines.append("5. **Adjust safety stock** for high-velocity items (increase buffer)\n")

    return "\n".join(lines)


# ============================================================================
# Main
# ============================================================================

def main():
    print("\n" + "=" * 60)
    print("  MegaMart Inventory Optimizer")
    print("=" * 60)

    if not DB_PATH.exists():
        print(f"\nERROR: Database not found at {DB_PATH}")
        print("Run the ETL pipeline first: python scripts/data_loader.py")
        return

    conn = sqlite3.connect(str(DB_PATH))
    results = {}

    # Run all analyses
    analyses = [
        ('low_stock',   'Low Stock Alert',         SQL_LOW_STOCK,            'low_stock_alert.csv'),
        ('velocity',    'Sales Velocity',           SQL_SALES_VELOCITY,       'sales_velocity.csv'),
        ('overstock',   'Overstock Candidates',     SQL_OVERSTOCK,            'overstock_candidates.csv'),
        ('supplier',    'Supplier Performance',     SQL_SUPPLIER_PERFORMANCE, 'supplier_performance.csv'),
        ('reliability', 'Supplier Reliability',     SQL_SUPPLIER_RELIABILITY, 'supplier_scorecard.csv'),
        ('reorder',     'Reorder Recommendations',  SQL_REORDER_ANALYSIS,     'reorder_recommendations.csv'),
    ]

    for key, title, sql, csv_name in analyses:
        print(f"\n  Running: {title}...")
        rows, columns = run_query(conn, sql)
        results[key] = {'rows': rows, 'columns': columns}

        save_csv(rows, columns, OUTPUT_DIR / csv_name)
        print(f"  Saved: {csv_name} ({len(rows)} rows)")
        print_table(rows, columns, title)

    # Charts
    print(f"\n{'='*60}")
    print("  Generating Charts...")
    print(f"{'='*60}")

    if HAS_MATPLOTLIB:
        create_inventory_status_chart(results['reorder']['rows'])
        create_supplier_scorecard_chart(results['reliability']['rows'])
    else:
        print("  Skipping charts")

    # Insights report
    print(f"\n{'='*60}")
    print("  Generating Inventory Report...")
    print(f"{'='*60}")

    report = generate_inventory_report(results)
    report_path = OUTPUT_DIR / 'inventory_insights.md'
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"  Saved: inventory_insights.md")

    conn.close()

    print(f"\n{'='*60}")
    print("  Inventory optimization complete!")
    print(f"{'='*60}\n")


if __name__ == '__main__':
    main()
