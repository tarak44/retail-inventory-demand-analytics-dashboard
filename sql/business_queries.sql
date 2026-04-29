-- Executive KPI Summary
WITH daily_inventory AS (
    SELECT
        date,
        SUM(units_sold) AS daily_units_sold,
        SUM(inventory_position_units) AS daily_inventory_units,
        SUM(inventory_value) AS daily_inventory_value
    FROM retail_inventory_cleaned
    GROUP BY date
)
SELECT
    ROUND(SUM(net_revenue), 2) AS total_revenue,
    ROUND(SUM(gross_sales), 2) AS gross_sales,
    SUM(units_sold) AS units_sold,
    ROUND(SUM(net_revenue) / COUNT(DISTINCT product_id), 2) AS revenue_per_sku,
    ROUND(SUM(net_revenue) / NULLIF(SUM(units_sold), 0), 2) AS average_selling_price,
    ROUND((AVG(daily_units_sold) * 365.0) / NULLIF(AVG(daily_inventory_units), 0), 2) AS inventory_turnover_ratio,
    ROUND(365.0 / NULLIF((AVG(daily_units_sold) * 365.0) / NULLIF(AVG(daily_inventory_units), 0), 0), 2) AS dio_days,
    ROUND(100.0 * AVG(stockout_risk_flag), 2) AS stockout_risk_rate_pct,
    ROUND(100.0 * AVG(overstock_flag), 2) AS overstock_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN dead_stock_flag = 1 THEN inventory_value ELSE 0 END) / NULLIF(SUM(inventory_value), 0), 2) AS dead_stock_pct,
    ROUND(AVG(daily_inventory_value), 2) AS avg_daily_inventory_value,
    ROUND(SUM(inventory_value_at_risk), 2) AS inventory_value_at_risk,
    ROUND(SUM(lost_revenue_from_stockouts), 2) AS lost_revenue_from_stockouts
FROM retail_inventory_cleaned
CROSS JOIN daily_inventory;

-- Category Contribution Analysis
SELECT
    category,
    ROUND(SUM(net_revenue), 2) AS revenue,
    ROUND(100.0 * SUM(net_revenue) / SUM(SUM(net_revenue)) OVER (), 2) AS revenue_contribution_pct,
    ROUND(100.0 * AVG(stockout_risk_flag), 2) AS stockout_risk_rate_pct,
    ROUND(100.0 * AVG(overstock_flag), 2) AS overstock_rate_pct,
    ROUND(SUM(lost_revenue_from_stockouts), 2) AS lost_revenue
FROM retail_inventory_cleaned
GROUP BY category
ORDER BY revenue DESC;

-- Top and Bottom SKU Performance
SELECT
    product_id,
    category,
    ROUND(SUM(net_revenue), 2) AS revenue,
    SUM(units_sold) AS units_sold,
    ROUND(AVG(sku_velocity_30d), 2) AS avg_daily_velocity,
    ROUND(100.0 * AVG(stockout_risk_flag), 2) AS stockout_risk_rate_pct,
    ROUND(SUM(lost_revenue_from_stockouts), 2) AS lost_revenue
FROM retail_inventory_cleaned
GROUP BY product_id, category
ORDER BY revenue DESC;

-- Monthly Trend Reporting
WITH max_snapshot AS (
    SELECT MAX(date) AS max_date
    FROM retail_inventory_cleaned
),
monthly_base AS (
    SELECT
        ric.date,
        ric.net_revenue,
        ric.units_sold,
        ric.stockout_risk_flag,
        ric.overstock_flag,
        ric.lost_revenue_from_stockouts
    FROM retail_inventory_cleaned ric
    CROSS JOIN max_snapshot ms
    WHERE
        ric.date < DATE_TRUNC('month', ms.max_date)
        OR ms.max_date = (DATE_TRUNC('month', ms.max_date) + INTERVAL '1 month - 1 day')::date
)
SELECT
    DATE_TRUNC('month', date) AS month,
    ROUND(SUM(net_revenue), 2) AS revenue,
    SUM(units_sold) AS units_sold,
    ROUND(100.0 * AVG(stockout_risk_flag), 2) AS stockout_risk_rate_pct,
    ROUND(100.0 * AVG(overstock_flag), 2) AS overstock_rate_pct,
    ROUND(SUM(lost_revenue_from_stockouts), 2) AS lost_revenue
FROM monthly_base
GROUP BY 1
ORDER BY 1;

-- Stock Risk Query
SELECT
    store_id,
    product_id,
    category,
    ROUND(AVG(days_of_cover), 2) AS avg_days_of_cover,
    ROUND(AVG(sku_velocity_30d), 2) AS avg_daily_velocity,
    ROUND(SUM(lead_time_exposure_value), 2) AS lead_time_exposure_value,
    ROUND(SUM(lost_revenue_from_stockouts), 2) AS lost_revenue,
    ROUND(SUM(inventory_value_at_risk), 2) AS inventory_value_at_risk
FROM retail_inventory_cleaned
GROUP BY store_id, product_id, category
ORDER BY lead_time_exposure_value DESC, lost_revenue DESC;

-- Reorder Recommendation Logic
SELECT
    store_id,
    product_id,
    category,
    MAX(date) AS latest_date,
    ROUND(AVG(sku_velocity_30d), 2) AS avg_daily_velocity,
    ROUND(AVG(days_of_cover), 2) AS avg_days_of_cover,
    ROUND(AVG(reorder_point_units), 0) AS reorder_point_units,
    ROUND(AVG(inventory_position_units), 0) AS inventory_position_units,
    ROUND(AVG(recommended_reorder_qty), 0) AS recommended_reorder_qty,
    ROUND(SUM(lead_time_exposure_value), 2) AS lead_time_exposure_value
FROM retail_inventory_cleaned
GROUP BY store_id, product_id, category
HAVING AVG(recommended_reorder_qty) > 0
ORDER BY lead_time_exposure_value DESC, recommended_reorder_qty DESC;

-- Dead Stock Monitoring
SELECT
    category,
    COUNT(*) FILTER (WHERE dead_stock_flag = 1) AS dead_stock_days,
    ROUND(SUM(CASE WHEN dead_stock_flag = 1 THEN inventory_value ELSE 0 END), 2) AS dead_stock_value,
    ROUND(100.0 * SUM(CASE WHEN dead_stock_flag = 1 THEN inventory_value ELSE 0 END) / NULLIF(SUM(inventory_value), 0), 2) AS dead_stock_share_pct
FROM retail_inventory_cleaned
GROUP BY category
ORDER BY dead_stock_value DESC;

-- Demand Volatility View
SELECT
    category,
    ROUND(AVG(demand_cv_30d), 3) AS avg_demand_volatility,
    ROUND(AVG(forecast_accuracy_pct) * 100, 2) AS avg_forecast_accuracy_pct,
    ROUND(SUM(lost_revenue_from_stockouts), 2) AS lost_revenue
FROM retail_inventory_cleaned
GROUP BY category
ORDER BY avg_demand_volatility DESC;
