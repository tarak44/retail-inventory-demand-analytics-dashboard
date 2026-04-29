# Retail Inventory & Demand Analytics Dashboard

Business-first retail analytics portfolio project built to demonstrate Data Analyst / BI Analyst capability across data cleaning, KPI design, SQL analysis, stakeholder storytelling, and Power BI dashboard development.

## Business Problem
Retail leaders need a decision-ready view of revenue, inventory productivity, stockout exposure, and replenishment priorities. The source data captures store-SKU level activity, but not the business answers required for executive, category, and planning decisions.

This project answers questions such as:
- Which categories and SKUs drive the most revenue?
- Where is inventory at risk of stockout or overstock?
- How much revenue is exposed because inventory is not aligned to demand?
- Which products and stores should be prioritized for replenishment action?

## Objective
Build a recruiter-ready analytics case study that combines:
- A cleaned analytical dataset
- KPI engineering for commercial and inventory performance
- SQL queries for business analysis
- A Power BI dashboard with three stakeholder-focused pages
- Executive-style written insights and recommendations

## Dataset
- Source: `Data/raw/retail_store_inventory_data.csv`
- Analytical period: `2022-01-01` to `2024-01-01`
- Grain: daily store-SKU snapshot
- Scope: `73,100` rows across `5` stores, `20` SKUs, and `5` business categories
- Output layer: `Data/cleaned/retail_inventory_cleaned.csv`

## KPI Snapshot
- Total Revenue: `$495.0M`
- Gross Sales: `$550.2M`
- Average Daily Inventory Value: `$1.23M`
- Inventory Turnover: `200.8x`
- DIO: `1.82` days
- Stockout Risk Rate: `61.9%`
- Overstock Rate: `14.2%`
- Dead Stock %: `0.86%`
- Inventory Value at Risk: `$52.0M`
- Lost Revenue from Stockouts: `$24.2M`
- Lead Time Exposure: `$243.4M`
- Recommended Reorder Qty (30D): `571.9K` units

## Dashboard Overview
The Power BI file contains three pages designed for different decision layers:

1. `Executive Overview`
   Commercial performance, inventory productivity, stockout pressure, and high-level category trends.
2. `Inventory & Stock Health`
   Working-capital risk, dead stock, overstock, store-level stock pressure, and reorder priority signals.
3. `Demand & Replenishment Insights`
   Velocity, volatility, lead-time exposure, and replenishment demand patterns for planners.

Power BI file:
- `dashboard/Retail Inventory & Demand Analytics Dashboard.pbix`

Dashboard design specification:
- `dashboard/retail_inventory_dashboard_spec.md`

## Dashboard Screenshots
### Executive Overview
![Executive Overview Dashboard](screenshots/executive-overview-dashboard.png)

### Inventory & Stock Health
![Inventory Stock Health Dashboard](screenshots/inventory-stock-health-dashboard.png)

### Demand & Replenishment Insights
![Demand Replenishment Insights Dashboard](screenshots/demand-replenishment-insights-dashboard.png)

## Page-Wise Breakdown
### 1. Executive Overview
- KPI cards for revenue, gross sales, average daily inventory value, turnover, stockout risk rate, and DIO
- Revenue trend over time
- Revenue contribution by category
- Category-level stockout risk comparison
- Regional inventory value distribution

### 2. Inventory & Stock Health
- Inventory value at risk, dead stock value, and overstock value KPIs
- Dead stock by category
- Overstock split by region
- Stockout risk by store
- SKUs needing reorder by category

### 3. Demand & Replenishment Insights
- Avg SKU velocity, demand volatility, lead-time exposure, recommended reorder quantity (30D), and revenue per SKU
- SKU velocity by category
- Demand volatility by region
- Recommended reorder quantity (30D) by category
- Lead-time exposure by store

## Key Business Insights
- `Groceries` is the largest revenue category, contributing `30.1%` of total revenue.
- `P0020` is the top revenue SKU, while `P0011` has the highest stockout-linked revenue leakage.
- Inventory is extremely lean, with high modeled stockout risk but low realized zero-inventory events.
- Working-capital risk is concentrated in a smaller set of overstocked and dead-stock positions rather than across the full assortment.
- Lead-time exposure is material, indicating replenishment timing is a major commercial lever.
- Monthly trend visuals use full months only to avoid distortion from the partial January 2024 endpoint.

## Business Impact
- Quantifies an estimated `$24.2M` revenue recovery opportunity tied to stock-constrained demand.
- Surfaces `$52.0M` of inventory value at risk across overstock and dead-stock positions.
- Highlights `$243.4M` of lead-time exposure under the modeled two-day replenishment assumption.
- Gives planners a prioritized lens for reorder intervention by category, SKU, and store.

## Tech Stack
- Python: `pandas`, `numpy`, `matplotlib`, `seaborn`, `nbformat`, `nbclient`
- SQL: PostgreSQL-style analytical SQL
- BI: Power BI
- Documentation: Markdown

## Repository Structure
```text
Retail Inventory & Demand Analytics Dashboard/
|-- dashboard/
|   |-- Retail Inventory & Demand Analytics Dashboard.pbix
|   `-- retail_inventory_dashboard_spec.md
|-- Data/
|   |-- raw/
|   |   `-- retail_store_inventory_data.csv
|   `-- cleaned/
|       |-- category_summary.csv
|       |-- monthly_summary.csv
|       |-- reorder_table.csv
|       |-- retail_inventory_cleaned.csv
|       |-- risk_matrix.csv
|       `-- sku_summary.csv
|-- notebooks/
|   `-- retail_inventory_analysis.ipynb
|-- reports/
|   `-- executive_summary.md
|-- screenshots/
|   |-- demand-replenishment-insights-dashboard.png
|   |-- executive-overview-dashboard.png
|   `-- inventory-stock-health-dashboard.png
|-- sql/
|   |-- business_queries.sql
|   `-- schema.sql
|-- visuals/
|   |-- category_contribution.png
|   |-- category_demand_heatmap.png
|   |-- dashboard_blueprint.png
|   |-- inventory_risk_matrix.png
|   |-- reorder_priority.png
|   |-- revenue_trend.png
|   |-- sku_pareto.png
|   `-- top_skus.png
|-- build_project.py
|-- requirements.txt
`-- README.md
```

## How to Use
1. Review the business context and outputs in this README.
2. Open `notebooks/retail_inventory_analysis.ipynb` for the full data-cleaning and KPI-engineering workflow.
3. Review `sql/schema.sql` and `sql/business_queries.sql` for the SQL layer.
4. Open `dashboard/Retail Inventory & Demand Analytics Dashboard.pbix` in Power BI Desktop to inspect the interactive dashboard.
5. Read `reports/executive_summary.md` for the management-style narrative summary.

## Resume-Ready Project Summary
Designed and delivered an end-to-end retail inventory and demand analytics solution using Python, SQL, and Power BI. Built a cleaned analytical layer from store-SKU operational data, engineered executive KPIs for revenue, stockout risk, inventory productivity, and replenishment planning, and translated findings into a three-page Power BI dashboard plus stakeholder-ready written recommendations.

## Notes
- The source data contains inconsistent category and region assignments, which were standardized in the cleaned analytical layer.
- Stockout risk in this project is modeled as a low-days-of-cover signal, not only as a realized zero-inventory event.
- Lead-time exposure is based on a two-day replenishment assumption for analytical comparison.
- Revenue trend visuals exclude the partial final month so time-series comparisons remain business-safe.
