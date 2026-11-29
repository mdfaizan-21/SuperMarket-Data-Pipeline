"""
MegaMart Sales Performance Reporter
======================================
Executes the sales analysis queries against the MegaMart database,
saves results as CSV files, generates visualizations, and produces
a summary insights report.

Usage:
    python scripts/sales_reporter.py

Outputs:
    outputs/q1_store_revenue.csv
    outputs/q2_top_products.csv
    outputs/q3_store_rankings.csv
    outputs/q4_top_products_per_store.csv
    outputs/q5_monthly_trends.csv
    outputs/q6_product_diversity.csv
    outputs/charts/store_revenue_comparison.png
    outputs/charts/top_products_bar.png
    outputs/charts/monthly_trends.png
    outputs/sales_insights.md
"""

import sqlite3
import csv
import os
from pathlib import Path

# Optional: matplotlib for charts
try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False
    print("WARNING: matplotlib not installed. Charts will be skipped.")
    print("  Install with: pip install matplotlib")


# ============================================================================
# Configuration
# ============================================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / 'database' / 'megamart.db'
OUTPUT_DIR = BASE_DIR / 'outputs'
CHART_DIR = OUTPUT_DIR / 'charts'


# ============================================================================
# SQL Queries
# ============================================================================

QUERIES = {
    'q1_store_revenue': {
        'title': 'Q1: Store Revenue Rankings (2024)',
        'description': 'Which store has the highest total revenue in 2024?',
        'sql': """
            SELECT
                s.store_id,
                s.store_name,
                s.location,
                SUM(st.quantity_sold * st.unit_price) AS total_revenue,
                COUNT(st.transaction_id) AS total_transactions,
                SUM(st.quantity_sold) AS total_units_sold
            FROM sales_transactions st
            JOIN stores s ON st.store_id = s.store_id
            WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
            GROUP BY s.store_id
            ORDER BY total_revenue DESC
        """
    },
    'q2_top_products': {
        'title': 'Q2: Top 5 Best-Selling Products by Quantity',
        'description': 'What are the top 5 best-selling products by quantity?',
        'sql': """
            SELECT
                p.product_id,
                p.product_name,
                p.category,
                SUM(st.quantity_sold) AS total_quantity_sold,
                SUM(st.quantity_sold * st.unit_price) AS total_revenue,
                COUNT(DISTINCT st.store_id) AS sold_in_stores
            FROM sales_transactions st
            JOIN products p ON st.product_id = p.product_id
            WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
            GROUP BY p.product_id
            ORDER BY total_quantity_sold DESC
            LIMIT 5
        """
    },
    'q3_store_rankings': {
        'title': 'Q3: Store Rankings by Revenue & Transactions',
        'description': 'How does each store rank by revenue and transaction count?',
        'sql': """
            SELECT
                s.store_name,
                s.location,
                SUM(st.quantity_sold * st.unit_price) AS total_revenue,
                COUNT(st.transaction_id) AS transaction_count,
                RANK() OVER (ORDER BY SUM(st.quantity_sold * st.unit_price) DESC) AS revenue_rank,
                RANK() OVER (ORDER BY COUNT(st.transaction_id) DESC) AS transaction_rank,
                ROUND(SUM(st.quantity_sold * st.unit_price) / COUNT(st.transaction_id), 2) AS avg_transaction_value
            FROM sales_transactions st
            JOIN stores s ON st.store_id = s.store_id
            WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
            GROUP BY s.store_id
            ORDER BY revenue_rank
        """
    },
    'q4_top_products_per_store': {
        'title': 'Q4: Top 3 Products per Store by Revenue',
        'description': 'Which products are most profitable per store?',
        'sql': """
            WITH product_store_revenue AS (
                SELECT
                    s.store_id,
                    s.store_name,
                    p.product_id,
                    p.product_name,
                    p.category,
                    SUM(st.quantity_sold * st.unit_price) AS product_revenue,
                    SUM(st.quantity_sold) AS units_sold,
                    ROW_NUMBER() OVER (
                        PARTITION BY s.store_id
                        ORDER BY SUM(st.quantity_sold * st.unit_price) DESC
                    ) AS rank_in_store
                FROM sales_transactions st
                JOIN stores s ON st.store_id = s.store_id
                JOIN products p ON st.product_id = p.product_id
                WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
                GROUP BY s.store_id, p.product_id
            )
            SELECT store_name, rank_in_store, product_name, category,
                   product_revenue, units_sold
            FROM product_store_revenue
            WHERE rank_in_store <= 3
            ORDER BY store_name, rank_in_store
        """
    },
    'q5_monthly_trends': {
        'title': 'Q5: Month-on-Month Sales Trends',
        'description': 'What is the month-on-month sales trend for each store?',
        'sql': """
            WITH monthly_sales AS (
                SELECT
                    s.store_id,
                    s.store_name,
                    strftime('%Y-%m', st.sale_date) AS sale_month,
                    SUM(st.quantity_sold * st.unit_price) AS monthly_revenue,
                    COUNT(st.transaction_id) AS monthly_transactions,
                    SUM(st.quantity_sold) AS monthly_units
                FROM sales_transactions st
                JOIN stores s ON st.store_id = s.store_id
                WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
                GROUP BY s.store_id, sale_month
            )
            SELECT
                store_name,
                sale_month,
                monthly_revenue,
                monthly_transactions,
                monthly_units,
                LAG(monthly_revenue) OVER (PARTITION BY store_id ORDER BY sale_month) AS prev_month_revenue,
                ROUND(
                    (monthly_revenue - LAG(monthly_revenue) OVER (PARTITION BY store_id ORDER BY sale_month))
                    * 100.0 / LAG(monthly_revenue) OVER (PARTITION BY store_id ORDER BY sale_month),
                    1
                ) AS mom_growth_pct
            FROM monthly_sales
            ORDER BY store_name, sale_month
        """
    },
    'q6_product_diversity': {
        'title': 'Q6: Product Sales Diversity by Store',
        'description': 'Which store has the most diverse product sales?',
        'sql': """
            SELECT
                s.store_name,
                s.location,
                COUNT(DISTINCT st.product_id) AS unique_products_sold,
                COUNT(DISTINCT p.category) AS unique_categories,
                COUNT(st.transaction_id) AS total_transactions,
                SUM(st.quantity_sold * st.unit_price) AS total_revenue
            FROM sales_transactions st
            JOIN stores s ON st.store_id = s.store_id
            JOIN products p ON st.product_id = p.product_id
            WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
            GROUP BY s.store_id
            ORDER BY unique_products_sold DESC, unique_categories DESC
        """
    }
}


# ============================================================================
# Helper Functions
# ============================================================================

def run_query(conn, sql):
    """Execute a SQL query and return (rows, column_names)."""
    cursor = conn.execute(sql)
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    return rows, columns


def save_csv(rows, columns, filepath):
    """Save query results to a CSV file."""
    os.makedirs(filepath.parent, exist_ok=True)
    with open(filepath, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(rows)


def format_currency(value):
    """Format a number as Indian Rupees."""
    if value is None:
        return "N/A"
    return f"₹{value:,.2f}"


def print_table(rows, columns, title=""):
    """Print a formatted table to console."""
    if title:
        print(f"\n{'='*70}")
        print(f"  {title}")
        print(f"{'='*70}")

    # Calculate column widths
    widths = [len(str(c)) for c in columns]
    for row in rows:
        for i, val in enumerate(row):
            widths[i] = max(widths[i], len(str(val) if val is not None else 'NULL'))

    # Cap column widths
    widths = [min(w, 25) for w in widths]

    # Header
    header = " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(columns))
    print(f"  {header}")
    print(f"  {'-+-'.join('-' * w for w in widths)}")

    # Rows
    for row in rows:
        line = " | ".join(
            str(v if v is not None else 'NULL')[:widths[i]].ljust(widths[i])
            for i, v in enumerate(row)
        )
        print(f"  {line}")


# ============================================================================
# Chart Generation
# ============================================================================

def create_store_revenue_chart(rows, columns):
    """Bar chart comparing store revenues."""
    if not HAS_MATPLOTLIB:
        return

    os.makedirs(CHART_DIR, exist_ok=True)

    store_names = [row[1] for row in rows]  # store_name
    revenues = [row[3] / 1000 for row in rows]  # total_revenue in thousands

    fig, ax = plt.subplots(figsize=(10, 6))
    colors = ['#2196F3', '#4CAF50', '#FF9800', '#9C27B0', '#F44336']
    bars = ax.bar(store_names, revenues, color=colors[:len(store_names)], edgecolor='white', linewidth=1.2)

    # Add value labels on bars
    for bar, rev in zip(bars, revenues):
        ax.text(bar.get_x() + bar.get_width()/2., bar.get_height() + max(revenues)*0.01,
                f'₹{rev:.1f}K', ha='center', va='bottom', fontweight='bold', fontsize=10)

    ax.set_title('Store Revenue Comparison (2024)', fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Store', fontsize=11)
    ax.set_ylabel('Revenue (₹ Thousands)', fontsize=11)
    ax.set_ylim(0, max(revenues) * 1.15)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.xticks(rotation=15, ha='right')
    plt.tight_layout()
    plt.savefig(CHART_DIR / 'store_revenue_comparison.png', dpi=150)
    plt.close()
    print("  Chart saved: charts/store_revenue_comparison.png")


def create_top_products_chart(rows, columns):
    """Horizontal bar chart of top products."""
    if not HAS_MATPLOTLIB:
        return

    os.makedirs(CHART_DIR, exist_ok=True)

    product_names = [row[1] for row in rows][::-1]  # Reverse for horizontal
    quantities = [row[3] for row in rows][::-1]

    fig, ax = plt.subplots(figsize=(10, 5))
    colors = ['#66BB6A', '#42A5F5', '#FFA726', '#AB47BC', '#EF5350'][::-1]
    bars = ax.barh(product_names, quantities, color=colors, edgecolor='white', linewidth=1.2)

    for bar, qty in zip(bars, quantities):
        ax.text(bar.get_width() + max(quantities)*0.01, bar.get_y() + bar.get_height()/2.,
                f'{qty:,}', ha='left', va='center', fontweight='bold', fontsize=10)

    ax.set_title('Top 5 Best-Selling Products by Quantity (2024)', fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Total Quantity Sold', fontsize=11)
    ax.set_xlim(0, max(quantities) * 1.15)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()
    plt.savefig(CHART_DIR / 'top_products_bar.png', dpi=150)
    plt.close()
    print("  Chart saved: charts/top_products_bar.png")


def create_monthly_trends_chart(rows, columns):
    """Line chart of monthly revenue trends per store."""
    if not HAS_MATPLOTLIB:
        return

    os.makedirs(CHART_DIR, exist_ok=True)

    # Group data by store
    store_data = {}
    for row in rows:
        store_name = row[0]
        month = row[1]
        revenue = row[2] / 1000  # In thousands

        if store_name not in store_data:
            store_data[store_name] = {'months': [], 'revenues': []}
        store_data[store_name]['months'].append(month)
        store_data[store_name]['revenues'].append(revenue)

    fig, ax = plt.subplots(figsize=(12, 6))
    colors = ['#2196F3', '#4CAF50', '#FF9800', '#9C27B0', '#F44336']
    markers = ['o', 's', '^', 'D', 'v']

    for i, (store, data) in enumerate(sorted(store_data.items())):
        # Use short month labels
        month_labels = [m.split('-')[1] for m in data['months']]
        ax.plot(month_labels, data['revenues'],
                color=colors[i % len(colors)],
                marker=markers[i % len(markers)],
                linewidth=2, markersize=5, label=store)

    ax.set_title('Monthly Revenue Trends by Store (2024)', fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Month', fontsize=11)
    ax.set_ylabel('Revenue (₹ Thousands)', fontsize=11)
    ax.legend(loc='upper left', fontsize=9, framealpha=0.9)
    ax.grid(True, alpha=0.3)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()
    plt.savefig(CHART_DIR / 'monthly_trends.png', dpi=150)
    plt.close()
    print("  Chart saved: charts/monthly_trends.png")


# ============================================================================
# Insights Generator
# ============================================================================

def generate_insights_report(results):
    """Generate a markdown insights report from query results."""
    report_lines = []
    report_lines.append("# MegaMart Sales Performance Insights (2024)\n")
    report_lines.append(f"**Generated**: Analysis of sales data from January to December 2024\n")
    report_lines.append("---\n")

    # Q1 Insight: Highest revenue store
    q1 = results['q1_store_revenue']
    if q1['rows']:
        top_store = q1['rows'][0]
        bottom_store = q1['rows'][-1]
        total_revenue = sum(row[3] for row in q1['rows'])
        report_lines.append("## 1. Store Revenue Performance\n")
        report_lines.append(f"**Top Performer**: {top_store[1]} ({top_store[2]}) with revenue of "
                          f"₹{top_store[3]:,.2f} from {top_store[4]:,} transactions.\n")
        report_lines.append(f"**Lowest Performer**: {bottom_store[1]} ({bottom_store[2]}) with revenue of "
                          f"₹{bottom_store[3]:,.2f}.\n")
        report_lines.append(f"**Total Chain Revenue**: ₹{total_revenue:,.2f}\n")

        report_lines.append("\n| Store | Location | Revenue | Transactions | Units Sold |")
        report_lines.append("| --- | --- | --- | --- | --- |")
        for row in q1['rows']:
            report_lines.append(f"| {row[1]} | {row[2]} | ₹{row[3]:,.2f} | {row[4]:,} | {row[5]:,} |")
        report_lines.append("")

    # Q2 Insight: Top products
    q2 = results['q2_top_products']
    if q2['rows']:
        report_lines.append("## 2. Top 5 Best-Selling Products\n")
        report_lines.append("| Rank | Product | Category | Qty Sold | Revenue | Stores |")
        report_lines.append("| --- | --- | --- | --- | --- | --- |")
        for i, row in enumerate(q2['rows'], 1):
            report_lines.append(f"| {i} | {row[1]} | {row[2]} | {row[3]:,} | ₹{row[4]:,.2f} | {row[5]} |")
        report_lines.append(f"\n**Key Insight**: {q2['rows'][0][1]} is the top seller with "
                          f"{q2['rows'][0][3]:,} units across {q2['rows'][0][5]} stores.\n")

    # Q3 Insight: Store rankings
    q3 = results['q3_store_rankings']
    if q3['rows']:
        report_lines.append("## 3. Store Rankings\n")
        report_lines.append("| Store | Revenue Rank | Txn Rank | Avg Txn Value |")
        report_lines.append("| --- | --- | --- | --- |")
        for row in q3['rows']:
            report_lines.append(f"| {row[0]} | #{int(row[4])} | #{int(row[5])} | ₹{row[6]:,.2f} |")
        report_lines.append("")

    # Q4 Insight: Top products per store
    q4 = results['q4_top_products_per_store']
    if q4['rows']:
        report_lines.append("## 4. Top Products per Store\n")
        current_store = None
        for row in q4['rows']:
            if row[0] != current_store:
                current_store = row[0]
                report_lines.append(f"\n### {current_store}\n")
                report_lines.append("| Rank | Product | Category | Revenue | Units |")
                report_lines.append("| --- | --- | --- | --- | --- |")
            report_lines.append(f"| {int(row[1])} | {row[2]} | {row[3]} | ₹{row[4]:,.2f} | {row[5]:,} |")
        report_lines.append("")

    # Q6 Insight: Product diversity
    q6 = results['q6_product_diversity']
    if q6['rows']:
        report_lines.append("## 5. Product Sales Diversity\n")
        report_lines.append("| Store | Location | Unique Products | Categories | Transactions |")
        report_lines.append("| --- | --- | --- | --- | --- |")
        for row in q6['rows']:
            report_lines.append(f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {row[4]:,} |")
        most_diverse = q6['rows'][0]
        report_lines.append(f"\n**Most Diverse**: {most_diverse[0]} sells {most_diverse[2]} unique products "
                          f"across {most_diverse[3]} categories.\n")

    # Recommendations
    report_lines.append("## 6. Key Recommendations\n")
    report_lines.append("1. **Invest in the top-performing store** — allocate more inventory and marketing budget")
    report_lines.append("2. **Stock best-sellers across all stores** — ensure top 5 products are available everywhere")
    report_lines.append("3. **Investigate underperforming stores** — analyze why some stores rank lower on revenue")
    report_lines.append("4. **Diversify product offerings** — stores with more unique products may attract more customers")
    report_lines.append("5. **Monitor monthly trends** — identify seasonal patterns for inventory planning\n")

    # Charts reference
    if HAS_MATPLOTLIB:
        report_lines.append("## 7. Visualizations\n")
        report_lines.append("- ![Store Revenue Comparison](charts/store_revenue_comparison.png)")
        report_lines.append("- ![Top Products](charts/top_products_bar.png)")
        report_lines.append("- ![Monthly Trends](charts/monthly_trends.png)\n")

    return "\n".join(report_lines)


# ============================================================================
# Main
# ============================================================================

def main():
    print("\n" + "=" * 60)
    print("  MegaMart Sales Performance Reporter")
    print("=" * 60)

    # Connect to database
    if not DB_PATH.exists():
        print(f"\nERROR: Database not found at {DB_PATH}")
        print("Run the ETL pipeline first: python scripts/data_loader.py")
        return

    conn = sqlite3.connect(str(DB_PATH))
    results = {}

    # Execute each query
    for query_key, query_info in QUERIES.items():
        print(f"\n  Running: {query_info['title']}...")
        rows, columns = run_query(conn, query_info['sql'])
        results[query_key] = {'rows': rows, 'columns': columns}

        # Save CSV
        csv_path = OUTPUT_DIR / f"{query_key}.csv"
        save_csv(rows, columns, csv_path)
        print(f"  Saved: {query_key}.csv ({len(rows)} rows)")

        # Print results
        print_table(rows, columns, query_info['title'])

    # Generate charts
    print(f"\n{'='*60}")
    print("  Generating Charts...")
    print(f"{'='*60}")

    if HAS_MATPLOTLIB:
        create_store_revenue_chart(results['q1_store_revenue']['rows'],
                                   results['q1_store_revenue']['columns'])
        create_top_products_chart(results['q2_top_products']['rows'],
                                  results['q2_top_products']['columns'])
        create_monthly_trends_chart(results['q5_monthly_trends']['rows'],
                                    results['q5_monthly_trends']['columns'])
    else:
        print("  Skipping charts (matplotlib not available)")

    # Generate insights report
    print(f"\n{'='*60}")
    print("  Generating Insights Report...")
    print(f"{'='*60}")

    report = generate_insights_report(results)
    report_path = OUTPUT_DIR / 'sales_insights.md'
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    print(f"  Saved: sales_insights.md")

    conn.close()

    print(f"\n{'='*60}")
    print("  Sales analysis complete!")
    print(f"{'='*60}")
    print(f"\n  Output files in: {OUTPUT_DIR}")
    print(f"  CSV results:    6 query result files")
    if HAS_MATPLOTLIB:
        print(f"  Charts:         {CHART_DIR}")
    print(f"  Insights:       {report_path}")
    print()


if __name__ == '__main__':
    main()
