# Executive Summary

## Key Findings
- The business delivered `$495.0M` in net revenue on `9,975,582` units sold across `5` stores and `20` products.
- `Groceries` is the highest-value category, contributing `30.1%` of revenue.
- `P0020` is the top revenue SKU, while `P0011` carries the highest revenue leakage from unmet demand.
- The inventory network is highly lean: annualized turnover is `200.8x` with DIO of `1.82` days.

## Business Risks
- Analytic stockout risk exposure is elevated at `61.9%` of store-SKU-days, indicating the network frequently operates below a two-day cover threshold.
- Inventory value at risk totals `$52.0M`, driven by a mix of localized overstock and dead-stock pockets.
- Estimated lost revenue from stockouts is `$24.2M`, while markdown cost totals `$55.3M`.
- Raw-data governance is weak: all products and stores show inconsistent category and region assignments in the source file, creating reporting-control risk.

## Financial Impact
- Revenue recovery opportunity from stock-constrained demand is approximately `$24.2M` over the analysis horizon.
- Lead-time exposure totals `$243.4M` under a two-day replenishment assumption, highlighting the value of differentiated service levels for high-velocity SKUs.
- Dead stock is limited as a percentage of total inventory value at `0.86%`, but the absolute capital tied in non-productive positions remains material.

## Operational Inefficiencies
- Restock efficiency is `36.3%`, which implies order quantities often diverge from analytically recommended replenishment levels.
- Reorder triggers occur on `88.2%` of observations, suggesting planners are managing a structurally tight network.
- Forecast accuracy averages `86.2%`, leaving room to refine demand sensing for volatile SKUs.

## Recommendations
1. Protect the highest-value categories with formal minimum-cover guardrails and exception alerts.
2. Prioritize the top lead-time exposure SKUs for immediate replenishment redesign and vendor follow-up.
3. Reduce localized overstock by rebalancing inventory across stores before applying additional markdowns.
4. Establish a governed product master and store master before scaling category or region scorecards.
5. Extend the data model with margin, supplier, and actual lead-time fields to support more realistic working-capital optimization.

## Next Steps
- Operationalize the Power BI dashboard with scheduled refresh and stakeholder distribution.
- Productionize the SQL views as a semantic model feeding executive KPI cards and planner worklists.
- Add service-level targets by category and alerting for stockout-risk SKUs.
- Validate the two-day lead-time assumption with supply chain stakeholders and run scenario analysis.
- Exclude the partial final month from executive revenue trends so month-to-month comparisons remain decision-safe.

## Priority Reorder Focus
| store_id | product_id | category    | lead_time_exposure |
| -------- | ---------- | ----------- | ------------------ |
| S005     | P0015      | Furniture   | 3,463,858.05       |
| S002     | P0020      | Toys        | 2,963,747.14       |
| S003     | P0013      | Groceries   | 2,912,281.30       |
| S004     | P0011      | Electronics | 2,900,928.49       |
| S003     | P0017      | Clothing    | 2,871,657.50       |
