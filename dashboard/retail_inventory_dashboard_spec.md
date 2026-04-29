# Power BI Dashboard Specification

## Design Principles
- Audience: executive leadership, inventory planners, category managers, and operations leads
- Design style: restrained, high-contrast, executive-grade, and minimal clutter
- Interaction: slicers for date, category, region, and store ID
- Analytical note: stockout metrics represent modeled stockout risk based on low days of cover

## Page 1: Executive Overview
**Purpose**
Summarize topline revenue performance, inventory productivity, and category-level stock pressure for leadership review.

**KPI Cards**
- Total Revenue
- Gross Sales
- Average Daily Inventory Value
- Inventory Turnover
- Stockout Risk Rate
- DIO

**Core Visuals**
- Revenue Trend
- Revenue by Category
- Stockout Risk by Category
- Inventory Value by Region

**Business Use**
- Track topline commercial performance
- Understand how lean the inventory network is operating
- Spot category-level stock pressure quickly
- Compare regional inventory concentration at a glance

## Page 2: Inventory & Stock Health
**Purpose**
Highlight inventory-at-risk positions, dead stock, overstock exposure, and replenishment pressure for planners and operations users.

**KPI Cards**
- Inventory Value at Risk
- Dead Stock Value
- Overstock Value
- Stockout Risk Rate
- SKUs Needing Reorder

**Core Visuals**
- Dead Stock Value by Category
- Overstock Value by Region
- Stockout Risk by Store ID
- SKUs Needing Reorder by Category

**Decision Rules**
- Stockout risk: less than two days of cover
- Overstock: more than three days of cover
- Dead stock: no trailing 30-day sales with positive inventory position
- Reorder need: recommended reorder quantity greater than zero

## Page 3: Demand & Replenishment Insights
**Purpose**
Show velocity, volatility, replenishment demand, and lead-time exposure so planners can prioritize supply actions.

**KPI Cards**
- Avg SKU Velocity 30D
- Demand Volatility
- Lead Time Exposure
- Recommended Reorder Qty (30D)
- Revenue per SKU

**Core Visuals**
- SKU Velocity by Category
- Demand Volatility by Region
- Recommended Reorder Qty (30D) by Category
- Lead Time Exposure by Store ID

**Business Use**
- Compare category movement speed
- Monitor demand instability by region
- See where replenishment need is concentrated
- Prioritize store-level lead-time exposure

## Recommended Measures
Power BI measure examples below assume the imported model table is named `fact_inventory`, sourced from the cleaned analytical layer.
- `Total Revenue = SUM(fact_inventory[net_revenue])`
- `Gross Sales = SUM(fact_inventory[gross_sales])`
- `Average Daily Inventory Value = AVERAGEX(VALUES(fact_inventory[date]), CALCULATE(SUM(fact_inventory[inventory_value])))`
- `Inventory Turnover = DIVIDE(AVERAGE(fact_inventory[units_sold]) * 365, AVERAGE(fact_inventory[inventory_position_units]))`
- `DIO = DIVIDE(365, [Inventory Turnover])`
- `Stockout Risk Rate = AVERAGE(fact_inventory[stockout_risk_flag])`
- `Inventory Value at Risk = SUM(fact_inventory[inventory_value_at_risk])`
- `Dead Stock Value = SUMX(FILTER(fact_inventory, fact_inventory[dead_stock_flag] = 1), fact_inventory[inventory_value])`
- `Overstock Value = SUM(fact_inventory[overstock_value])`
- `SKUs Needing Reorder = CALCULATE(DISTINCTCOUNT(fact_inventory[product_id]), FILTER(fact_inventory, fact_inventory[recommended_reorder_qty] > 0))`
- `Avg SKU Velocity 30D = AVERAGE(fact_inventory[sku_velocity_30d])`
- `Demand Volatility = AVERAGE(fact_inventory[demand_cv_30d])`
- `Lead Time Exposure = SUM(fact_inventory[lead_time_exposure_value])`
- `Recommended Reorder Qty (30D) = CALCULATE(SUM(fact_inventory[recommended_reorder_qty]), DATESINPERIOD(fact_inventory[date], MAX(fact_inventory[date]), -30, DAY))`
- `Revenue per SKU = DIVIDE(SUM(fact_inventory[net_revenue]), DISTINCTCOUNT(fact_inventory[product_id]))`

## Layout Guidance
- Keep KPI cards in a single clean row below the slicers
- Use consistent label casing across all pages
- Reserve saturated color only for the primary data marks
- Keep charts readable at exported screenshot resolution
