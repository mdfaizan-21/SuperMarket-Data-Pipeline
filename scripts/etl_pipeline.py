"""
MegaMart ETL Pipeline — Comparative Store Performance Dashboard
=================================================================
Computes 7 KPIs for each store, handles data quality edge cases,
and generates a comprehensive HTML dashboard with charts and tables.

Usage:
    python scripts/etl_pipeline.py

Outputs:
    outputs/dashboard_data.csv       — KPI data for all stores
    outputs/monthly_trend_data.csv   — Monthly revenue data
    outputs/top_categories_data.csv  — Top categories per store
    outputs/dashboard.html           — Interactive HTML dashboard
    outputs/charts/dashboard_*.png   — Dashboard charts
"""

import sqlite3
import csv
import os
import json
from datetime import datetime
from pathlib import Path

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mticker
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


# ============================================================================
# Configuration
# ============================================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / 'database' / 'megamart.db'
OUTPUT_DIR = BASE_DIR / 'outputs'
CHART_DIR = OUTPUT_DIR / 'charts'


# ============================================================================
# KPI Queries
# ============================================================================

SQL_DASHBOARD = """
    SELECT
        s.store_id,
        s.store_name,
        s.location,
        COALESCE(s.manager_name, 'Vacant') AS manager_name,
        SUM(st.quantity_sold * st.unit_price) AS total_revenue,
        ROUND(SUM(st.quantity_sold * st.unit_price) / COUNT(st.transaction_id), 2) AS avg_txn_value,
        COUNT(DISTINCT st.product_id) AS unique_products,
        ROUND(100.0 * SUM(st.quantity_sold * st.unit_price) /
              (SELECT SUM(st2.quantity_sold * st2.unit_price)
               FROM sales_transactions st2
               WHERE st2.sale_date BETWEEN '2024-01-01' AND '2024-12-31'), 1) AS market_share_pct,
        COUNT(st.transaction_id) AS total_transactions,
        SUM(st.quantity_sold) AS total_units_sold
    FROM sales_transactions st
    JOIN stores s ON st.store_id = s.store_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY s.store_id
    ORDER BY total_revenue DESC
"""

SQL_INVENTORY_TURNOVER = """
    SELECT
        s.store_id,
        ROUND(CAST(COALESCE(sales.total_sold, 0) AS FLOAT) /
              NULLIF(AVG(i.quantity_on_hand), 0), 2) AS inventory_turnover
    FROM stores s
    JOIN inventory i ON i.store_id = s.store_id
    LEFT JOIN (
        SELECT store_id, SUM(quantity_sold) AS total_sold
        FROM sales_transactions
        WHERE sale_date BETWEEN '2024-01-01' AND '2024-12-31'
        GROUP BY store_id
    ) sales ON sales.store_id = s.store_id
    GROUP BY s.store_id
"""

SQL_MONTHLY_TREND = """
    SELECT
        s.store_id,
        s.store_name,
        strftime('%Y-%m', st.sale_date) AS month,
        SUM(st.quantity_sold * st.unit_price) AS revenue,
        COUNT(st.transaction_id) AS transactions
    FROM sales_transactions st
    JOIN stores s ON st.store_id = s.store_id
    WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
    GROUP BY s.store_id, month
    ORDER BY s.store_id, month
"""

SQL_TOP_CATEGORIES = """
    WITH cs AS (
        SELECT s.store_id, s.store_name, p.category,
               SUM(st.quantity_sold * st.unit_price) AS revenue,
               ROW_NUMBER() OVER (PARTITION BY s.store_id ORDER BY SUM(st.quantity_sold * st.unit_price) DESC) AS rn
        FROM sales_transactions st
        JOIN stores s ON st.store_id = s.store_id
        JOIN products p ON st.product_id = p.product_id
        WHERE st.sale_date BETWEEN '2024-01-01' AND '2024-12-31'
        GROUP BY s.store_id, p.category
    )
    SELECT store_id, store_name, rn, category, revenue
    FROM cs WHERE rn <= 3
    ORDER BY store_id, rn
"""

SQL_LOW_STOCK_COUNT = """
    SELECT s.store_id,
           SUM(CASE WHEN i.quantity_on_hand = 0 THEN 1 ELSE 0 END) AS out_of_stock,
           SUM(CASE WHEN i.quantity_on_hand > 0 AND i.quantity_on_hand < 50 THEN 1 ELSE 0 END) AS low_stock
    FROM inventory i
    JOIN stores s ON i.store_id = s.store_id
    GROUP BY s.store_id
"""


# ============================================================================
# ETL Pipeline Class
# ============================================================================

class DashboardETL:

    def __init__(self):
        self.conn = None
        self.store_kpis = []
        self.monthly_data = []
        self.category_data = []
        self.chain_total = 0

    def extract(self):
        """Extract all KPI data from the database."""
        print("  Extracting KPI data...")
        self.conn = sqlite3.connect(str(DB_PATH))

        # Main dashboard KPIs
        cursor = self.conn.execute(SQL_DASHBOARD)
        cols = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
        self.store_kpis = [dict(zip(cols, row)) for row in rows]

        # Inventory turnover
        cursor = self.conn.execute(SQL_INVENTORY_TURNOVER)
        turnover_map = {row[0]: row[1] for row in cursor.fetchall()}

        for store in self.store_kpis:
            store['inventory_turnover'] = turnover_map.get(store['store_id'], 0)

        # Low stock counts
        cursor = self.conn.execute(SQL_LOW_STOCK_COUNT)
        stock_map = {row[0]: {'out_of_stock': row[1], 'low_stock': row[2]} for row in cursor.fetchall()}
        for store in self.store_kpis:
            sid = store['store_id']
            store['out_of_stock'] = stock_map.get(sid, {}).get('out_of_stock', 0)
            store['low_stock'] = stock_map.get(sid, {}).get('low_stock', 0)

        # Monthly trend
        cursor = self.conn.execute(SQL_MONTHLY_TREND)
        cols = [d[0] for d in cursor.description]
        self.monthly_data = [dict(zip(cols, row)) for row in cursor.fetchall()]

        # Top categories
        cursor = self.conn.execute(SQL_TOP_CATEGORIES)
        cols = [d[0] for d in cursor.description]
        self.category_data = [dict(zip(cols, row)) for row in cursor.fetchall()]

        self.chain_total = sum(s['total_revenue'] for s in self.store_kpis)
        print(f"  Extracted data for {len(self.store_kpis)} stores")

    def transform(self):
        """Handle edge cases, format, compute derived metrics."""
        print("  Transforming data...")

        for store in self.store_kpis:
            store['total_revenue'] = round(store['total_revenue'], 2)
            store['avg_txn_value'] = round(store['avg_txn_value'], 2)
            store['inventory_turnover'] = round(store.get('inventory_turnover', 0) or 0, 2)
            store['revenue_formatted'] = f"₹{store['total_revenue']:,.2f}"
            store['avg_txn_formatted'] = f"₹{store['avg_txn_value']:,.2f}"

            # Assign top categories
            store['top_categories'] = [
                c for c in self.category_data if c['store_id'] == store['store_id']
            ]

        print(f"  Chain total revenue: ₹{self.chain_total:,.2f}")

    def load_csv(self):
        """Save dashboard data to CSV files."""
        print("  Saving CSV outputs...")
        os.makedirs(OUTPUT_DIR, exist_ok=True)

        # Main KPI CSV
        kpi_fields = ['store_id', 'store_name', 'location', 'manager_name',
                       'total_revenue', 'avg_txn_value', 'unique_products',
                       'market_share_pct', 'inventory_turnover',
                       'total_transactions', 'total_units_sold',
                       'out_of_stock', 'low_stock']
        with open(OUTPUT_DIR / 'dashboard_data.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=kpi_fields, extrasaction='ignore')
            w.writeheader()
            w.writerows(self.store_kpis)

        # Monthly trend CSV
        with open(OUTPUT_DIR / 'monthly_trend_data.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['store_id', 'store_name', 'month', 'revenue', 'transactions'])
            w.writeheader()
            w.writerows(self.monthly_data)

        # Top categories CSV
        with open(OUTPUT_DIR / 'top_categories_data.csv', 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['store_id', 'store_name', 'rn', 'category', 'revenue'])
            w.writeheader()
            w.writerows(self.category_data)

        print("  Saved: dashboard_data.csv, monthly_trend_data.csv, top_categories_data.csv")

    def load_charts(self):
        """Generate dashboard charts."""
        if not HAS_MATPLOTLIB:
            print("  Skipping charts (matplotlib not available)")
            return

        print("  Generating dashboard charts...")
        os.makedirs(CHART_DIR, exist_ok=True)

        names = [s['store_name'].replace(' Store', '') for s in self.store_kpis]
        revenues = [s['total_revenue'] / 1000 for s in self.store_kpis]
        shares = [s['market_share_pct'] for s in self.store_kpis]
        turnovers = [s['inventory_turnover'] for s in self.store_kpis]
        avg_txns = [s['avg_txn_value'] for s in self.store_kpis]

        colors = ['#2196F3', '#4CAF50', '#FF9800', '#9C27B0', '#F44336']

        # Combined dashboard figure
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        fig.suptitle('MegaMart Store Performance Dashboard (2024)',
                     fontsize=16, fontweight='bold', y=0.98)

        # Revenue comparison
        ax = axes[0, 0]
        bars = ax.bar(names, revenues, color=colors, edgecolor='white')
        for bar, rev in zip(bars, revenues):
            ax.text(bar.get_x() + bar.get_width()/2., bar.get_height() + 1,
                    f'₹{rev:.0f}K', ha='center', fontsize=9, fontweight='bold')
        ax.set_title('Total Revenue (₹ Thousands)', fontweight='bold')
        ax.set_ylim(0, max(revenues) * 1.15)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        # Market share pie
        ax = axes[0, 1]
        ax.pie(shares, labels=names, colors=colors, autopct='%1.1f%%',
               startangle=90, textprops={'fontsize': 9})
        ax.set_title('Market Share (%)', fontweight='bold')

        # Avg transaction value
        ax = axes[1, 0]
        bars = ax.barh(names[::-1], avg_txns[::-1], color=colors[::-1], edgecolor='white')
        for bar, val in zip(bars, avg_txns[::-1]):
            ax.text(bar.get_width() + 5, bar.get_y() + bar.get_height()/2.,
                    f'₹{val:.0f}', ha='left', va='center', fontsize=9, fontweight='bold')
        ax.set_title('Avg Transaction Value (₹)', fontweight='bold')
        ax.set_xlim(0, max(avg_txns) * 1.2)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        # Monthly trends
        ax = axes[1, 1]
        store_months = {}
        for d in self.monthly_data:
            sid = d['store_id']
            if sid not in store_months:
                store_months[sid] = {'months': [], 'revenues': [], 'name': d['store_name'].replace(' Store', '')}
            store_months[sid]['months'].append(d['month'][-2:])
            store_months[sid]['revenues'].append(d['revenue'] / 1000)

        for i, (sid, data) in enumerate(sorted(store_months.items())):
            ax.plot(data['months'], data['revenues'], color=colors[i],
                    marker='o', markersize=3, linewidth=1.5, label=data['name'])
        ax.set_title('Monthly Revenue Trends (₹K)', fontweight='bold')
        ax.legend(fontsize=7, loc='upper left')
        ax.grid(True, alpha=0.3)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        plt.tight_layout(rect=[0, 0, 1, 0.95])
        plt.savefig(CHART_DIR / 'dashboard_combined.png', dpi=150)
        plt.close()
        print("  Chart saved: charts/dashboard_combined.png")

    def load_html(self):
        """Generate an HTML dashboard report."""
        print("  Generating HTML dashboard...")

        # Build monthly data JSON for inline chart
        monthly_json = {}
        for d in self.monthly_data:
            name = d['store_name']
            if name not in monthly_json:
                monthly_json[name] = []
            monthly_json[name].append({'month': d['month'], 'revenue': d['revenue']})

        # Build category data per store
        cat_html = ""
        for store in self.store_kpis:
            cats = store.get('top_categories', [])
            cat_items = "".join(
                f"<span class='cat-badge'>{c['category']} (₹{c['revenue']:,.0f})</span>"
                for c in cats
            )
            cat_html += f"<!-- categories for {store['store_name']} -->"

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MegaMart Store Performance Dashboard</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: #f0f2f5; color: #333; }}
        .header {{ background: linear-gradient(135deg, #1a237e, #283593); color: white; padding: 24px 40px; }}
        .header h1 {{ font-size: 28px; margin-bottom: 4px; }}
        .header p {{ font-size: 14px; opacity: 0.85; }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}

        /* Chain Summary */
        .chain-summary {{ display: flex; gap: 16px; margin-bottom: 24px; flex-wrap: wrap; }}
        .summary-card {{ flex: 1; min-width: 200px; background: white; border-radius: 10px; padding: 20px;
                        box-shadow: 0 2px 8px rgba(0,0,0,0.08); text-align: center; }}
        .summary-card .value {{ font-size: 28px; font-weight: 700; color: #1a237e; }}
        .summary-card .label {{ font-size: 12px; color: #888; text-transform: uppercase; letter-spacing: 1px; margin-top: 4px; }}

        /* Store Cards */
        .store-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; margin-bottom: 24px; }}
        .store-card {{ background: white; border-radius: 10px; padding: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
        .store-card h3 {{ color: #1a237e; margin-bottom: 4px; font-size: 18px; }}
        .store-card .location {{ color: #666; font-size: 13px; margin-bottom: 12px; }}
        .store-card .manager {{ color: #888; font-size: 12px; margin-bottom: 12px; }}

        .kpi-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }}
        .kpi {{ text-align: center; padding: 10px; background: #f8f9fa; border-radius: 8px; }}
        .kpi .kpi-value {{ font-size: 20px; font-weight: 700; }}
        .kpi .kpi-label {{ font-size: 11px; color: #888; text-transform: uppercase; }}
        .kpi.revenue .kpi-value {{ color: #2e7d32; }}
        .kpi.share .kpi-value {{ color: #1565c0; }}
        .kpi.txn .kpi-value {{ color: #e65100; }}
        .kpi.turnover .kpi-value {{ color: #6a1b9a; }}

        .cat-badges {{ margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; }}
        .cat-badge {{ background: #e8eaf6; color: #283593; padding: 3px 10px; border-radius: 12px; font-size: 11px; }}

        .stock-alert {{ margin-top: 10px; font-size: 12px; }}
        .alert-red {{ color: #d32f2f; font-weight: 600; }}
        .alert-orange {{ color: #f57c00; }}

        /* Table */
        .data-table {{ width: 100%; border-collapse: collapse; background: white; border-radius: 10px; overflow: hidden;
                      box-shadow: 0 2px 8px rgba(0,0,0,0.08); margin-bottom: 24px; }}
        .data-table th {{ background: #1a237e; color: white; padding: 12px 16px; text-align: left; font-size: 13px; }}
        .data-table td {{ padding: 10px 16px; border-bottom: 1px solid #eee; font-size: 13px; }}
        .data-table tr:hover {{ background: #f5f5f5; }}
        .data-table .num {{ text-align: right; font-variant-numeric: tabular-nums; }}

        .section-title {{ font-size: 20px; font-weight: 700; color: #1a237e; margin: 24px 0 12px; }}
        .footer {{ text-align: center; padding: 20px; color: #999; font-size: 12px; }}
    </style>
</head>
<body>

<div class="header">
    <h1>🛒 MegaMart Store Performance Dashboard</h1>
    <p>Comparative analysis across 5 stores — January to December 2024</p>
</div>

<div class="container">

    <!-- Chain Summary -->
    <div class="chain-summary">
        <div class="summary-card">
            <div class="value">₹{self.chain_total:,.0f}</div>
            <div class="label">Total Chain Revenue</div>
        </div>
        <div class="summary-card">
            <div class="value">{sum(s['total_transactions'] for s in self.store_kpis):,}</div>
            <div class="label">Total Transactions</div>
        </div>
        <div class="summary-card">
            <div class="value">{sum(s['total_units_sold'] for s in self.store_kpis):,}</div>
            <div class="label">Total Units Sold</div>
        </div>
        <div class="summary-card">
            <div class="value">{len(self.store_kpis)}</div>
            <div class="label">Active Stores</div>
        </div>
    </div>

    <!-- Store Cards -->
    <div class="section-title">Store Performance Cards</div>
    <div class="store-grid">
"""

        for store in self.store_kpis:
            cats = store.get('top_categories', [])
            cat_badges = "".join(
                f'<span class="cat-badge">{c["category"]}</span>' for c in cats
            )
            oos = store.get('out_of_stock', 0)
            ls = store.get('low_stock', 0)
            stock_html = ""
            if oos > 0:
                stock_html += f'<span class="alert-red">🔴 {oos} out of stock</span> '
            if ls > 0:
                stock_html += f'<span class="alert-orange">🟡 {ls} low stock</span>'

            html += f"""
        <div class="store-card">
            <h3>{store['store_name']}</h3>
            <div class="location">📍 {store['location']}</div>
            <div class="manager">👤 Manager: {store['manager_name']}</div>
            <div class="kpi-grid">
                <div class="kpi revenue">
                    <div class="kpi-value">{store['revenue_formatted']}</div>
                    <div class="kpi-label">Revenue</div>
                </div>
                <div class="kpi share">
                    <div class="kpi-value">{store['market_share_pct']}%</div>
                    <div class="kpi-label">Market Share</div>
                </div>
                <div class="kpi txn">
                    <div class="kpi-value">{store['avg_txn_formatted']}</div>
                    <div class="kpi-label">Avg Txn Value</div>
                </div>
                <div class="kpi turnover">
                    <div class="kpi-value">{store['inventory_turnover']}x</div>
                    <div class="kpi-label">Inv. Turnover</div>
                </div>
            </div>
            <div class="cat-badges">{cat_badges}</div>
            <div class="stock-alert">{stock_html}</div>
        </div>
"""

        html += """
    </div>

    <!-- Comparison Table -->
    <div class="section-title">KPI Comparison Table</div>
    <table class="data-table">
        <thead>
            <tr>
                <th>Store</th>
                <th>Location</th>
                <th class="num">Revenue</th>
                <th class="num">Avg Txn</th>
                <th class="num">Products</th>
                <th class="num">Share</th>
                <th class="num">Turnover</th>
                <th class="num">Transactions</th>
            </tr>
        </thead>
        <tbody>
"""
        for s in self.store_kpis:
            html += f"""
            <tr>
                <td><strong>{s['store_name']}</strong></td>
                <td>{s['location']}</td>
                <td class="num">{s['revenue_formatted']}</td>
                <td class="num">{s['avg_txn_formatted']}</td>
                <td class="num">{s['unique_products']}</td>
                <td class="num">{s['market_share_pct']}%</td>
                <td class="num">{s['inventory_turnover']}x</td>
                <td class="num">{s['total_transactions']:,}</td>
            </tr>"""

        html += f"""
        </tbody>
    </table>

    <!-- Top Categories -->
    <div class="section-title">Top 3 Categories by Store</div>
    <table class="data-table">
        <thead>
            <tr><th>Store</th><th>Rank</th><th>Category</th><th class="num">Revenue</th></tr>
        </thead>
        <tbody>
"""
        for c in self.category_data:
            html += f"""
            <tr>
                <td>{c['store_name']}</td>
                <td>#{c['rn']}</td>
                <td>{c['category']}</td>
                <td class="num">₹{c['revenue']:,.2f}</td>
            </tr>"""

        html += f"""
        </tbody>
    </table>

</div>

<div class="footer">
    MegaMart Data Engineering Pipeline — Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')}
    &nbsp;|&nbsp; Data period: Jan–Dec 2024
</div>

</body>
</html>
"""
        dashboard_path = OUTPUT_DIR / 'dashboard.html'
        with open(dashboard_path, 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"  Saved: dashboard.html")

    def run(self):
        """Execute the full ETL pipeline."""
        print("\n" + "=" * 60)
        print("  MegaMart Dashboard ETL Pipeline")
        print("=" * 60 + "\n")

        if not DB_PATH.exists():
            print(f"ERROR: Database not found at {DB_PATH}")
            print("Run the data loader first: python scripts/data_loader.py")
            return

        try:
            self.extract()
            self.transform()
            self.load_csv()
            self.load_charts()
            self.load_html()

            print(f"\n{'='*60}")
            print("  Dashboard pipeline complete!")
            print(f"{'='*60}")
            print(f"\n  Dashboard:  {OUTPUT_DIR / 'dashboard.html'}")
            print(f"  CSV data:   {OUTPUT_DIR / 'dashboard_data.csv'}")
            if HAS_MATPLOTLIB:
                print(f"  Charts:     {CHART_DIR / 'dashboard_combined.png'}")
            print()

        finally:
            if self.conn:
                self.conn.close()


# ============================================================================
# Entry Point
# ============================================================================

if __name__ == '__main__':
    etl = DashboardETL()
    etl.run()
