# Power BI Dashboard Specification

## Design Principles
- Audience: executive leadership, inventory planners, category managers, operations leads
- Design style: restrained, high-contrast, executive-grade, minimal clutter
- Interaction: slicers for date, category, store, region, and inventory health segment
- Base assumption: two-day replenishment lead time in KPI logic

## Page 1: Executive Overview
**Purpose**
Summarize topline commercial performance, inventory productivity, and enterprise-level stock pressure.

**KPI Cards**
- Total Revenue
- Gross Sales
- Units Sold
- Inventory Turnover Ratio
- DIO
- Stockout Risk Rate
- Average Daily Inventory Value
- Lost Revenue from Stockouts

**Core Visuals**
- Monthly revenue trend using full months only, with stockout-risk overlay
- Category contribution bar chart
- Pareto view of revenue by SKU
- Summary table of top revenue categories with stockout risk rate and lost revenue

## Page 2: Inventory & Stock Health
**Purpose**
Help planners and operations leaders prioritize the largest stock risks and working-capital inefficiencies.

**Core Visuals**
- Inventory risk matrix: days of cover vs velocity, bubble size by lost revenue, color by inventory value at risk
- Top low-stock SKUs table
- Overstocked SKU table
- Dead stock summary by category
- Reorder recommendation table by store and SKU

**Decision Rules**
- Stockout risk: less than two days of cover
- Overstock: more than three days of cover
- Dead stock: no trailing 30-day sales with positive inventory position

## Page 3: Demand & Replenishment Insights
**Purpose**
Show demand behavior, volatility, forecast signal quality, and category momentum.

**KPI Cards**
- Avg SKU Velocity (30D)
- Demand Volatility
- Lead Time Exposure
- Recommended Reorder Qty (30D)
- Revenue per SKU

**Core Visuals**
- Category demand heatmap by month
- Units sold trend by category
- Forecast accuracy vs volatility scatter by category
- Fast vs slow moving SKU segmentation
- Category demand trend table with volatility, revenue, and markdown cost

## Recommended Measures
- `Total Revenue = SUM(retail_inventory_cleaned[net_revenue])`
- `Average Daily Inventory Value = AVERAGEX(VALUES(retail_inventory_cleaned[date]), CALCULATE(SUM(retail_inventory_cleaned[inventory_value])))`
- `Stockout Risk Rate = AVERAGE(retail_inventory_cleaned[stockout_risk_flag])`
- `Overstock Rate = AVERAGE(retail_inventory_cleaned[overstock_flag])`
- `Dead Stock % = DIVIDE(SUMX(FILTER(retail_inventory_cleaned, retail_inventory_cleaned[dead_stock_flag] = 1), retail_inventory_cleaned[inventory_value]), SUM(retail_inventory_cleaned[inventory_value]))`
- `Lost Revenue from Stockouts = SUM(retail_inventory_cleaned[lost_revenue_from_stockouts])`
- `Inventory Value at Risk = SUM(retail_inventory_cleaned[inventory_value_at_risk])`
- `Forecast Accuracy % = AVERAGE(retail_inventory_cleaned[forecast_accuracy_pct])`
- `Recommended Reorder Qty (30D) = CALCULATE(SUM(retail_inventory_cleaned[recommended_reorder_qty]), DATESINPERIOD(retail_inventory_cleaned[date], MAX(retail_inventory_cleaned[date]), -30, DAY))`

## Layout Guidance
- Use a muted white and slate background with deep blue emphasis for cards and line charts.
- Keep all visuals aligned to a 12-column grid.
- Reserve alert colors for risk thresholds only.
- Avoid dense tables on the executive page; move operational detail to Page 2.
