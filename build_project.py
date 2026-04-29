from __future__ import annotations

import math
from pathlib import Path

import nbformat as nbf
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib import pyplot as plt
from matplotlib.ticker import FuncFormatter
from nbclient import NotebookClient
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(r"c:\Users\thara\Retail Inventory & Demand Analytics Dashboard")
RAW_SOURCE = ROOT / "Data" / "raw" / "retail_store_inventory_data.csv"


def setup_directories() -> dict[str, Path]:
    paths = {
        "data_raw": ROOT / "data" / "raw",
        "data_cleaned": ROOT / "data" / "cleaned",
        "notebooks": ROOT / "notebooks",
        "sql": ROOT / "sql",
        "dashboard": ROOT / "dashboard",
        "reports": ROOT / "reports",
        "visuals": ROOT / "visuals",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def load_and_prepare() -> tuple[pd.DataFrame, dict[str, object]]:
    df = pd.read_csv(RAW_SOURCE, parse_dates=["Date"])
    df["source_category"] = df["Category"]
    df["source_region"] = df["Region"]

    product_category_master = (
        df.groupby("Product ID")["Category"].agg(lambda s: s.mode().sort_values().iat[0])
    )
    store_region_master = (
        df.groupby("Store ID")["Region"].agg(lambda s: s.mode().sort_values().iat[0])
    )

    df["Category"] = df["Product ID"].map(product_category_master)
    df["Region"] = df["Store ID"].map(store_region_master)

    df.columns = [
        col.strip()
        .lower()
        .replace("/", "_")
        .replace(" ", "_")
        .replace("__", "_")
        for col in df.columns
    ]

    issue_counts = {
        "negative_forecast_rows": int((df["demand_forecast"] < 0).sum()),
        "product_category_conflicts": int(
            (df.groupby("product_id")["source_category"].nunique() > 1).sum()
        ),
        "store_region_conflicts": int(
            (df.groupby("store_id")["source_region"].nunique() > 1).sum()
        ),
        "duplicate_rows": int(df.duplicated().sum()),
    }

    df["demand_forecast_raw"] = df["demand_forecast"]
    df["demand_forecast"] = df["demand_forecast"].clip(lower=0)
    df["holiday_promotion"] = df["holiday_promotion"].astype(int)
    df["discount_rate"] = df["discount"] / 100.0
    df["gross_sales"] = df["units_sold"] * df["price"]
    df["net_price"] = df["price"] * (1 - df["discount_rate"])
    df["net_revenue"] = df["units_sold"] * df["net_price"]
    df["markdown_value"] = df["gross_sales"] - df["net_revenue"]
    df["ending_inventory_units"] = df["inventory_level"] - df["units_sold"]
    df["inventory_position_units"] = df["ending_inventory_units"] + df["units_ordered"]
    df["inventory_value"] = df["inventory_position_units"].clip(lower=0) * df["net_price"]
    df["gross_inventory_value"] = (
        df["inventory_position_units"].clip(lower=0) * df["price"]
    )
    df["forecast_error_units"] = df["units_sold"] - df["demand_forecast"]
    df["abs_forecast_error_units"] = df["forecast_error_units"].abs()
    df["price_index_vs_competitor"] = df["price"] / df["competitor_pricing"]
    df["competitive_gap_pct"] = (df["price"] - df["competitor_pricing"]) / df[
        "competitor_pricing"
    ]
    df["is_discounted"] = (df["discount"] > 0).astype(int)
    df["month"] = df["date"].dt.to_period("M").dt.to_timestamp()
    df["quarter"] = df["date"].dt.to_period("Q").astype(str)
    df["year"] = df["date"].dt.year
    df["month_name"] = df["date"].dt.strftime("%b")
    df["week_start"] = df["date"] - pd.to_timedelta(df["date"].dt.weekday, unit="D")
    df["day_name"] = df["date"].dt.day_name()

    df = df.sort_values(["store_id", "product_id", "date"]).reset_index(drop=True)
    grp = df.groupby(["store_id", "product_id"], sort=False)
    df["sku_velocity_7d"] = grp["units_sold"].transform(
        lambda s: s.rolling(7, min_periods=3).mean()
    )
    df["sku_velocity_30d"] = grp["units_sold"].transform(
        lambda s: s.rolling(30, min_periods=7).mean()
    )
    df["rolling_30d_units_sold"] = grp["units_sold"].transform(
        lambda s: s.rolling(30, min_periods=7).sum()
    )
    df["demand_volatility_30d"] = grp["units_sold"].transform(
        lambda s: s.rolling(30, min_periods=7).std()
    )
    df["demand_volatility_30d"] = df["demand_volatility_30d"].fillna(0)
    df["demand_cv_30d"] = (
        df["demand_volatility_30d"] / df["sku_velocity_30d"].replace(0, np.nan)
    ).fillna(0)
    df["forecast_accuracy_pct"] = (
        1
        - (
            df["abs_forecast_error_units"]
            / df["demand_forecast"].replace(0, np.nan)
        )
    ).clip(lower=0, upper=1)
    df["forecast_accuracy_pct"] = df["forecast_accuracy_pct"].fillna(0)

    lead_time_days = 2
    safety_stock = df["demand_volatility_30d"] * math.sqrt(lead_time_days)
    reorder_point = np.ceil(
        df["sku_velocity_30d"].fillna(df["units_sold"]) * lead_time_days + safety_stock
    )
    df["lead_time_days_assumed"] = lead_time_days
    df["safety_stock_units"] = np.ceil(safety_stock)
    df["reorder_point_units"] = reorder_point
    df["recommended_reorder_qty"] = np.maximum(
        df["reorder_point_units"] - df["inventory_position_units"], 0
    )
    df["days_of_cover"] = (
        df["inventory_position_units"] / df["sku_velocity_30d"].replace(0, np.nan)
    )
    df["days_of_cover"] = df["days_of_cover"].replace([np.inf, -np.inf], np.nan)
    df["days_of_cover"] = df["days_of_cover"].fillna(df["inventory_position_units"])
    df["realized_stockout_flag"] = (df["ending_inventory_units"] <= 0).astype(int)
    df["stockout_risk_flag"] = (df["days_of_cover"] < lead_time_days).astype(int)
    df["overstock_flag"] = (df["days_of_cover"] > 3).astype(int)
    df["dead_stock_flag"] = (
        (df["rolling_30d_units_sold"].fillna(0) == 0)
        & (df["inventory_position_units"] > 0)
    ).astype(int)
    df["unmet_demand_units"] = np.maximum(df["demand_forecast"] - df["units_sold"], 0)
    df["lost_revenue_from_stockouts"] = df["unmet_demand_units"] * df["net_price"]
    df["lead_time_exposure_units"] = np.maximum(
        df["sku_velocity_30d"].fillna(df["units_sold"]) * lead_time_days
        - df["inventory_position_units"],
        0,
    )
    df["lead_time_exposure_value"] = df["lead_time_exposure_units"] * df["net_price"]
    df["overstock_units"] = np.maximum(
        df["inventory_position_units"]
        - df["sku_velocity_30d"].fillna(df["units_sold"]) * 3,
        0,
    )
    df["overstock_value"] = df["overstock_units"] * df["net_price"]
    df["inventory_value_at_risk"] = np.where(
        df["overstock_flag"] == 1,
        df["overstock_value"],
        0,
    ) + np.where(df["dead_stock_flag"] == 1, df["inventory_value"], 0)
    df["inventory_health_segment"] = np.select(
        [
            df["dead_stock_flag"] == 1,
            df["overstock_flag"] == 1,
            df["stockout_risk_flag"] == 1,
        ],
        ["Dead Stock", "Overstocked", "Stockout Risk"],
        default="Balanced",
    )
    df["velocity_segment"] = pd.qcut(
        df["sku_velocity_30d"].rank(method="first"),
        3,
        labels=["Slow Moving", "Core", "Fast Moving"],
    )
    df["volatility_segment"] = pd.qcut(
        df["demand_cv_30d"].rank(method="first"),
        3,
        labels=["Stable", "Moderate", "Volatile"],
    )

    outlier_cols = [
        "inventory_level",
        "units_sold",
        "units_ordered",
        "demand_forecast",
        "price",
        "competitor_pricing",
    ]
    outlier_counts: dict[str, int] = {}
    for col in outlier_cols:
        q1 = df[col].quantile(0.25)
        q3 = df[col].quantile(0.75)
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outlier_counts[col] = int(((df[col] < lower) | (df[col] > upper)).sum())

    metadata = {
        "raw_columns": 15,
        "shape": df.shape,
        "date_min": df["date"].min().strftime("%Y-%m-%d"),
        "date_max": df["date"].max().strftime("%Y-%m-%d"),
        "stores": int(df["store_id"].nunique()),
        "products": int(df["product_id"].nunique()),
        "categories": int(df["category"].nunique()),
        "regions": int(df["region"].nunique()),
        "issue_counts": issue_counts,
        "outlier_counts": outlier_counts,
        "lead_time_days_assumed": lead_time_days,
    }

    return df, metadata


def build_kpis(df: pd.DataFrame) -> dict[str, float]:
    avg_daily_units_sold = df.groupby("date")["units_sold"].sum().mean()
    avg_daily_inventory_units = df.groupby("date")["inventory_position_units"].sum().mean()
    inventory_turnover_ratio = (avg_daily_units_sold * 365) / avg_daily_inventory_units
    dio = 365 / inventory_turnover_ratio
    last_date = pd.Timestamp(df["date"].max())
    reorder_window_start = last_date - pd.Timedelta(days=29)

    reorder_events = (df["recommended_reorder_qty"] > 0).mean() * 100
    reorder_base = df["recommended_reorder_qty"].replace(0, np.nan)
    restock_efficiency = (
        1
        - (
            (df["units_ordered"] - df["recommended_reorder_qty"]).abs()
            / reorder_base
        )
    ).clip(lower=0, upper=1)

    kpis = {
        "total_revenue": float(df["net_revenue"].sum()),
        "gross_sales": float(df["gross_sales"].sum()),
        "units_sold": float(df["units_sold"].sum()),
        "revenue_per_sku": float(
            df.groupby("product_id")["net_revenue"].sum().mean()
        ),
        "avg_selling_price": float(df["net_revenue"].sum() / df["units_sold"].sum()),
        "inventory_turnover_ratio": float(inventory_turnover_ratio),
        "days_inventory_outstanding": float(dio),
        "stockout_risk_rate": float(df["stockout_risk_flag"].mean() * 100),
        "realized_stockout_rate": float(df["realized_stockout_flag"].mean() * 100),
        "overstock_rate": float(df["overstock_flag"].mean() * 100),
        "dead_stock_pct": float(
            df.loc[df["dead_stock_flag"] == 1, "inventory_value"].sum()
            / df["inventory_value"].sum()
            * 100
        ),
        "inventory_value_at_risk": float(df["inventory_value_at_risk"].sum()),
        "sku_velocity": float(df["units_sold"].sum() / df["product_id"].nunique() / df["date"].nunique()),
        "demand_volatility": float(df["demand_cv_30d"].mean()),
        "recommended_reorder_qty_30d": float(
            df.loc[df["date"] >= reorder_window_start, "recommended_reorder_qty"].sum()
        ),
        "reorder_frequency": float(reorder_events),
        "restock_efficiency": float(restock_efficiency.fillna(0).mean() * 100),
        "supplier_lead_time_impact": float(df["lead_time_exposure_value"].sum()),
        "lost_revenue_from_stockouts": float(df["lost_revenue_from_stockouts"].sum()),
        "avg_daily_inventory_value": float(df.groupby("date")["inventory_value"].sum().mean()),
        "forecast_accuracy_pct": float(df["forecast_accuracy_pct"].mean() * 100),
        "markdown_cost": float(df["markdown_value"].sum()),
    }
    return kpis


def currency_formatter(value: float) -> str:
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    if abs(value) >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.0f}"


def pct_formatter(value: float) -> str:
    return f"{value:.1f}%"


def dataframe_to_markdown_like(frame: pd.DataFrame) -> str:
    headers = list(frame.columns)
    widths = [max(len(str(col)), frame[col].astype(str).map(len).max()) for col in headers]
    header_row = "| " + " | ".join(f"{col:<{widths[idx]}}" for idx, col in enumerate(headers)) + " |"
    divider_row = "| " + " | ".join("-" * widths[idx] for idx, _ in enumerate(headers)) + " |"
    body_rows = []
    for row in frame.itertuples(index=False):
        body_rows.append(
            "| "
            + " | ".join(f"{str(value):<{widths[idx]}}" for idx, value in enumerate(row))
            + " |"
        )
    return "\n".join([header_row, divider_row, *body_rows])


def build_summary_tables(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    sku_summary = (
        df.groupby(["product_id", "category"])
        .agg(
            revenue=("net_revenue", "sum"),
            units_sold=("units_sold", "sum"),
            avg_daily_velocity=("sku_velocity_30d", "mean"),
            stockout_risk_rate=("stockout_risk_flag", "mean"),
            overstock_rate=("overstock_flag", "mean"),
            lost_revenue=("lost_revenue_from_stockouts", "sum"),
            demand_volatility=("demand_cv_30d", "mean"),
            avg_days_cover=("days_of_cover", "mean"),
        )
        .reset_index()
    )
    sku_summary["revenue_share_pct"] = (
        sku_summary["revenue"] / sku_summary["revenue"].sum() * 100
    )
    sku_summary = sku_summary.sort_values("revenue", ascending=False).reset_index(drop=True)
    sku_summary["cumulative_revenue_share_pct"] = sku_summary["revenue_share_pct"].cumsum()
    sku_summary["abc_segment"] = np.select(
        [
            sku_summary["cumulative_revenue_share_pct"] <= 70,
            sku_summary["cumulative_revenue_share_pct"] <= 90,
        ],
        ["A", "B"],
        default="C",
    )

    category_summary = (
        df.groupby("category")
        .agg(
            revenue=("net_revenue", "sum"),
            units_sold=("units_sold", "sum"),
            avg_discount=("discount_rate", "mean"),
            stockout_risk_rate=("stockout_risk_flag", "mean"),
            overstock_rate=("overstock_flag", "mean"),
            lost_revenue=("lost_revenue_from_stockouts", "sum"),
            inventory_value=("inventory_value", "mean"),
            forecast_accuracy=("forecast_accuracy_pct", "mean"),
        )
        .reset_index()
        .sort_values("revenue", ascending=False)
    )
    category_summary["revenue_share_pct"] = (
        category_summary["revenue"] / category_summary["revenue"].sum() * 100
    )

    monthly_source = df.copy()
    latest_date = pd.Timestamp(monthly_source["date"].max())
    if not latest_date.is_month_end:
        monthly_source = monthly_source[
            monthly_source["date"] < latest_date.to_period("M").to_timestamp()
        ]

    monthly_summary = (
        monthly_source.groupby("month")
        .agg(
            revenue=("net_revenue", "sum"),
            units_sold=("units_sold", "sum"),
            stockout_risk_rate=("stockout_risk_flag", "mean"),
            overstock_rate=("overstock_flag", "mean"),
            lost_revenue=("lost_revenue_from_stockouts", "sum"),
            inventory_value=("inventory_value", "mean"),
        )
        .reset_index()
    )

    risk_matrix = (
        df.groupby(["product_id", "category"])
        .agg(
            avg_days_cover=("days_of_cover", "mean"),
            avg_daily_velocity=("sku_velocity_30d", "mean"),
            lost_revenue=("lost_revenue_from_stockouts", "sum"),
            inventory_risk_value=("inventory_value_at_risk", "sum"),
        )
        .reset_index()
    )

    reorder_table = (
        df.groupby(["store_id", "product_id", "category"])
        .agg(
            latest_date=("date", "max"),
            avg_daily_velocity=("sku_velocity_30d", "mean"),
            avg_days_cover=("days_of_cover", "mean"),
            reorder_qty=("recommended_reorder_qty", "mean"),
            lead_time_exposure=("lead_time_exposure_value", "sum"),
            lost_revenue=("lost_revenue_from_stockouts", "sum"),
        )
        .reset_index()
    )
    reorder_table = reorder_table.sort_values(
        ["lead_time_exposure", "reorder_qty"], ascending=False
    )

    return {
        "sku_summary": sku_summary,
        "category_summary": category_summary,
        "monthly_summary": monthly_summary,
        "risk_matrix": risk_matrix,
        "reorder_table": reorder_table,
    }


def save_cleaned_data(paths: dict[str, Path], df: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> None:
    raw_target = paths["data_raw"] / "retail_store_inventory_data.csv"
    RAW_SOURCE.replace(raw_target) if False else None
    if not raw_target.exists():
        raw_target.write_bytes(RAW_SOURCE.read_bytes())

    cleaned_target = paths["data_cleaned"] / "retail_inventory_cleaned.csv"
    df.to_csv(cleaned_target, index=False)

    for name, table in tables.items():
        table.to_csv(paths["data_cleaned"] / f"{name}.csv", index=False)


def style_axes(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", alpha=0.2, linestyle="--")


def build_visuals(paths: dict[str, Path], df: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> None:
    sns.set_theme(style="whitegrid", palette="deep")
    visuals = paths["visuals"]
    revenue_fmt = FuncFormatter(lambda x, pos: f"${x / 1_000_000:.0f}M")

    monthly = tables["monthly_summary"]
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(monthly["month"], monthly["revenue"], linewidth=2.5, color="#0B5CAD")
    ax.set_title("Revenue Trend (Full Months Only)", fontsize=16, loc="left", pad=16)
    ax.set_ylabel("Net Revenue")
    ax.yaxis.set_major_formatter(revenue_fmt)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(visuals / "revenue_trend.png", dpi=200)
    plt.close(fig)

    category = tables["category_summary"]
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(category["category"], category["revenue"], color="#1F3A5F")
    ax.set_title("Category Contribution", fontsize=16, loc="left", pad=16)
    ax.set_ylabel("Net Revenue")
    ax.yaxis.set_major_formatter(revenue_fmt)
    for bar, share in zip(bars, category["revenue_share_pct"]):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            f"{share:.1f}%",
            ha="center",
            va="bottom",
            fontsize=10,
        )
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(visuals / "category_contribution.png", dpi=200)
    plt.close(fig)

    sku = tables["sku_summary"].copy().head(10)
    fig, ax = plt.subplots(figsize=(11, 6))
    ax.bar(sku["product_id"], sku["revenue"], color="#2A9D8F")
    ax.set_title("Top 10 Revenue SKUs", fontsize=16, loc="left", pad=16)
    ax.set_ylabel("Net Revenue")
    ax.yaxis.set_major_formatter(revenue_fmt)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(visuals / "top_skus.png", dpi=200)
    plt.close(fig)

    pareto = tables["sku_summary"].copy()
    fig, ax1 = plt.subplots(figsize=(12, 6))
    ax1.bar(pareto["product_id"], pareto["revenue_share_pct"], color="#457B9D")
    ax1.set_ylabel("Revenue Share %")
    ax1.set_title("SKU Revenue Concentration", fontsize=16, loc="left", pad=16)
    ax2 = ax1.twinx()
    ax2.plot(
        pareto["product_id"],
        pareto["cumulative_revenue_share_pct"],
        color="#E76F51",
        marker="o",
        linewidth=2,
    )
    ax2.set_ylabel("Cumulative Share %")
    ax2.axhline(80, color="#E76F51", linestyle="--", linewidth=1)
    style_axes(ax1)
    ax2.grid(False)
    fig.tight_layout()
    fig.savefig(visuals / "sku_pareto.png", dpi=200)
    plt.close(fig)

    risk = tables["risk_matrix"]
    fig, ax = plt.subplots(figsize=(11, 6))
    scatter = ax.scatter(
        risk["avg_days_cover"],
        risk["avg_daily_velocity"],
        s=risk["lost_revenue"] / 2500,
        c=risk["inventory_risk_value"],
        cmap="RdYlBu_r",
        alpha=0.8,
        edgecolor="black",
        linewidth=0.3,
    )
    ax.axvline(2, color="#D62828", linestyle="--", linewidth=1)
    ax.axvline(3, color="#F4A261", linestyle="--", linewidth=1)
    ax.set_title("Inventory Risk Matrix", fontsize=16, loc="left", pad=16)
    ax.set_xlabel("Average Days of Cover")
    ax.set_ylabel("Average Daily Velocity")
    cbar = fig.colorbar(scatter, ax=ax)
    cbar.ax.set_ylabel("Inventory Value at Risk")
    for _, row in risk.nlargest(6, "inventory_risk_value").iterrows():
        ax.text(row["avg_days_cover"], row["avg_daily_velocity"], row["product_id"], fontsize=9)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(visuals / "inventory_risk_matrix.png", dpi=200)
    plt.close(fig)

    monthly_cat = (
        df.groupby(["month", "category"])["units_sold"].sum().reset_index()
    )
    pivot = monthly_cat.pivot(index="month", columns="category", values="units_sold")
    fig, ax = plt.subplots(figsize=(12, 6))
    sns.heatmap(pivot.T, cmap="Blues", ax=ax)
    ax.set_title("Category Demand Heatmap", fontsize=16, loc="left", pad=16)
    ax.set_xlabel("Month")
    ax.set_ylabel("")
    fig.tight_layout()
    fig.savefig(visuals / "category_demand_heatmap.png", dpi=200)
    plt.close(fig)

    reorder = tables["reorder_table"].head(12).copy()
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.barh(
        reorder["store_id"] + " | " + reorder["product_id"],
        reorder["lead_time_exposure"],
        color="#B56576",
    )
    ax.set_title("Highest Lead-Time Exposure", fontsize=16, loc="left", pad=16)
    ax.set_xlabel("Revenue at Risk")
    ax.xaxis.set_major_formatter(revenue_fmt)
    style_axes(ax)
    fig.tight_layout()
    fig.savefig(visuals / "reorder_priority.png", dpi=200)
    plt.close(fig)

    build_dashboard_blueprint(paths)


def draw_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, font, fill: str) -> None:
    draw.text(xy, text, font=font, fill=fill)


def build_dashboard_blueprint(paths: dict[str, Path]) -> None:
    width, height = 1600, 900
    image = Image.new("RGB", (width, height), "#F4F7FB")
    draw = ImageDraw.Draw(image)
    font_title = ImageFont.load_default()
    font_body = ImageFont.load_default()

    draw.rounded_rectangle((35, 30, 1565, 870), radius=24, fill="#FFFFFF", outline="#D9E2EC", width=2)
    draw_text(draw, (60, 50), "Retail Inventory & Demand Analytics Dashboard Blueprint", font_title, "#102A43")

    page_specs = [
        (70, 120, "Page 1: Executive Overview"),
        (545, 120, "Page 2: Inventory & Stock Health"),
        (1020, 120, "Page 3: Demand & Replenishment Insights"),
    ]

    for left, top, title in page_specs:
        draw.rounded_rectangle((left, top, left + 430, top + 680), radius=18, fill="#F8FAFC", outline="#CBD2D9", width=2)
        draw_text(draw, (left + 18, top + 16), title, font_title, "#243B53")
        for row in range(2):
            for col in range(3):
                x1 = left + 18 + col * 132
                y1 = top + 56 + row * 90
                draw.rounded_rectangle((x1, y1, x1 + 110, y1 + 62), radius=12, fill="#FFFFFF", outline="#D9E2EC")
        draw.rounded_rectangle((left + 18, top + 250, left + 412, top + 410), radius=14, fill="#FFFFFF", outline="#D9E2EC")
        draw.rounded_rectangle((left + 18, top + 430, left + 205, top + 652), radius=14, fill="#FFFFFF", outline="#D9E2EC")
        draw.rounded_rectangle((left + 225, top + 430, left + 412, top + 652), radius=14, fill="#FFFFFF", outline="#D9E2EC")

    image.save(paths["visuals"] / "dashboard_blueprint.png")


def build_notebook(
    paths: dict[str, Path],
    metadata: dict[str, object],
    kpis: dict[str, float],
    tables: dict[str, pd.DataFrame],
) -> None:
    notebook_path = paths["notebooks"] / "retail_inventory_analysis.ipynb"
    cleaned_rel = "../data/cleaned/retail_inventory_cleaned.csv"

    top_category = tables["category_summary"].iloc[0]
    top_sku = tables["sku_summary"].iloc[0]
    risk_sku = tables["sku_summary"].sort_values("lost_revenue", ascending=False).iloc[0]

    md_intro = f"""
# Retail Inventory & Demand Analytics Dashboard

## Business Context
The retailer operates a multi-store network with daily inventory snapshots by SKU and needs a management view of revenue performance, stock health, replenishment pressure, and revenue leakage. Leadership is balancing two opposing risks: understocking high-velocity products that suppress sales, and overstocking slower lines that consume working capital.

## Problem Statement
The current operating data captures inventory, sales, ordering activity, pricing, promotions, and demand forecasts, but it is not yet structured for executive decision-making. The objective of this engagement is to convert the raw operational file into an analyst-ready performance layer that supports category management, replenishment planning, and senior leadership reporting.

## Why This Matters Financially
- Lost demand from stock-constrained SKUs erodes topline revenue and weakens promotional ROI.
- Excess inventory ties up capital, increases markdown exposure, and distorts replenishment priorities.
- Weak master-data controls on category and region mappings create reporting risk for category managers and operations leaders.

## Stakeholders
- Category Managers
- Supply Chain and Replenishment Teams
- Inventory Planners
- Store Operations Leaders
- Executive Leadership

## Business Objectives
1. Quantify revenue, demand, inventory productivity, and stock risk at daily store-SKU level.
2. Identify the products and categories that contribute the most commercial value.
3. Flag understocked, overstocked, and dead-stock inventory positions.
4. Estimate revenue leakage from stock pressure and replenishment misalignment.
5. Translate the data into an executive dashboard blueprint and clear action plan.

## Analytical Questions
- Which products and categories drive the largest share of revenue?
- Where is the inventory network most exposed to stockouts?
- Which SKUs are carrying avoidable capital through overstock?
- How stable is demand by SKU and category?
- What financial upside exists from better replenishment discipline?

## Expected Impact
This case study is designed as a business-first analytics engagement: leadership gets a concise KPI stack, inventory planners get reorder priorities, and category owners get a commercial view of growth, risk, and demand behavior.
"""

    md_audit = f"""
## Data Audit & Quality Assessment

**Dataset Profile**
- Observations: `{metadata["shape"][0]:,}`
- Columns: `{metadata["shape"][1]}`
- Date range: `{metadata["date_min"]}` to `{metadata["date_max"]}`
- Stores: `{metadata["stores"]}`
- Products: `{metadata["products"]}`
- Categories after standardization: `{metadata["categories"]}`
- Regions after standardization: `{metadata["regions"]}`

**Material Data Quality Issues**
- Negative demand forecasts: `{metadata["issue_counts"]["negative_forecast_rows"]:,}` rows were clipped to zero for analytical use.
- Product-category inconsistencies: `{metadata["issue_counts"]["product_category_conflicts"]}` product IDs mapped to multiple categories in the raw file.
- Store-region inconsistencies: `{metadata["issue_counts"]["store_region_conflicts"]}` stores mapped to multiple regions in the raw file.
- Duplicate rows: `{metadata["issue_counts"]["duplicate_rows"]}`

**Business Assumptions Applied**
1. Category is standardized to the modal category per `product_id`.
2. Region is standardized to the modal region per `store_id`.
3. A two-day replenishment lead time is assumed for stock-risk and reorder logic.
4. Inventory turnover is calculated as an annualized unit-based proxy because item cost is not available.
5. Outliers are assessed but preserved unless they violate business logic, because high volume days are operationally plausible.

**Outlier Review**
- Inventory level outliers: `{metadata["outlier_counts"]["inventory_level"]:,}`
- Units sold outliers: `{metadata["outlier_counts"]["units_sold"]:,}`
- Units ordered outliers: `{metadata["outlier_counts"]["units_ordered"]:,}`
- Demand forecast outliers: `{metadata["outlier_counts"]["demand_forecast"]:,}`
- Price outliers: `{metadata["outlier_counts"]["price"]:,}`
- Competitor pricing outliers: `{metadata["outlier_counts"]["competitor_pricing"]:,}`
"""

    md_kpis = f"""
## KPI Definitions

- `Total Revenue`: net revenue after markdown impact.
- `Gross Sales`: units sold multiplied by list price.
- `Revenue per SKU`: average revenue generated per product over the analysis period.
- `Average Selling Price`: total net revenue divided by units sold.
- `Inventory Turnover Ratio`: annualized units sold divided by average daily inventory position.
- `Days Inventory Outstanding (DIO)`: `365 / inventory_turnover_ratio`.
- `Stockout Risk Rate`: share of store-SKU-days with less than two days of cover.
- `Overstock Rate`: share of store-SKU-days with more than three days of cover.
- `Dead Stock %`: share of inventory value in positions with no trailing 30-day sales.
- `Inventory Value at Risk`: overstock value plus dead-stock value.
- `SKU Velocity`: average daily units sold per product.
- `Demand Volatility`: average 30-day coefficient of variation of units sold.
- `Recommended Reorder Qty (30D)`: total recommended reorder quantity across the latest 30 calendar days in the analysis window.
- `Reorder Frequency`: share of observations requiring a positive reorder recommendation.
- `Restock Efficiency`: how closely ordered units align to analytically recommended reorder quantities.
- `Supplier Lead Time Impact`: revenue exposed when inventory position cannot cover the assumed lead-time demand.
- `Lost Revenue from Stockouts`: unmet demand multiplied by net selling price.
"""

    md_findings = f"""
## Executive Findings

- The business generated `{currency_formatter(kpis["total_revenue"])}` in net revenue and `{currency_formatter(kpis["gross_sales"])}` in gross sales on `{kpis["units_sold"]:,.0f}` units sold.
- Revenue concentration is moderate rather than extreme. The leading category is **{top_category["category"]}**, contributing `{top_category["revenue_share_pct"]:.1f}%` of total revenue.
- The highest revenue SKU is **{top_sku["product_id"]}**, yet the largest revenue leakage exposure sits with **{risk_sku["product_id"]}**, where stock pressure suppresses upside.
- Stock pressure is the primary operational issue: the analytic stockout risk rate is `{kpis["stockout_risk_rate"]:.1f}%`, versus only `{kpis["realized_stockout_rate"]:.1f}%` realized zero-stock events. This gap suggests latent risk appears before shelves fully empty.
- Inventory is lean overall, with annualized turnover at `{kpis["inventory_turnover_ratio"]:.1f}x` and DIO at `{kpis["days_inventory_outstanding"]:.2f}` days. That supports cash efficiency but leaves little buffer for volatile demand.
- Inventory value at risk totals `{currency_formatter(kpis["inventory_value_at_risk"])}`, while estimated revenue leakage from stockouts reaches `{currency_formatter(kpis["lost_revenue_from_stockouts"])}`.
"""

    code_setup = f"""
import numpy as np
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

pd.set_option('display.max_columns', 80)
pd.set_option('display.float_format', lambda x: f'{{x:,.2f}}')

df = pd.read_csv(r'{cleaned_rel}', parse_dates=['date', 'month', 'week_start'])
df.head()
"""

    code_profile = """
profile = pd.DataFrame({
    'dtype': df.dtypes.astype(str),
    'nulls': df.isna().sum(),
    'null_pct': (df.isna().mean() * 100).round(2),
    'distinct_values': df.nunique()
}).sort_values(['nulls', 'distinct_values'], ascending=[False, False])
profile
"""

    code_kpi_block = """
kpi_summary = pd.Series({
    'Total Revenue ($)': df['net_revenue'].sum(),
    'Gross Sales ($)': df['gross_sales'].sum(),
    'Units Sold': df['units_sold'].sum(),
    'Revenue per SKU ($)': df.groupby('product_id')['net_revenue'].sum().mean(),
    'Average Selling Price ($)': df['net_revenue'].sum() / df['units_sold'].sum(),
    'Inventory Turnover Ratio (x)': (df.groupby('date')['units_sold'].sum().mean() * 365) / df.groupby('date')['inventory_position_units'].sum().mean(),
    'DIO (days)': 365 / ((df.groupby('date')['units_sold'].sum().mean() * 365) / df.groupby('date')['inventory_position_units'].sum().mean()),
    'Stockout Risk Rate (%)': df['stockout_risk_flag'].mean() * 100,
    'Overstock Rate (%)': df['overstock_flag'].mean() * 100,
    'Dead Stock (%)': (df.loc[df['dead_stock_flag'] == 1, 'inventory_value'].sum() / df['inventory_value'].sum()) * 100,
    'Inventory Value at Risk ($)': df['inventory_value_at_risk'].sum(),
    'Lost Revenue from Stockouts ($)': df['lost_revenue_from_stockouts'].sum(),
    'Recommended Reorder Qty (30D)': df.loc[df['date'] >= (df['date'].max() - pd.Timedelta(days=29)), 'recommended_reorder_qty'].sum(),
    'Forecast Accuracy (%)': df['forecast_accuracy_pct'].mean() * 100,
    'Restock Efficiency (%)': (
        1 - ((df['units_ordered'] - df['recommended_reorder_qty']).abs() / df['recommended_reorder_qty'].replace(0, np.nan))
    ).clip(0, 1).fillna(0).mean() * 100,
}).to_frame('value')
kpi_summary
"""

    code_eda = """
sns.set_theme(style='whitegrid', palette='deep')
currency_fmt = FuncFormatter(lambda x, pos: f'${x / 1_000_000:.0f}M')

category_summary = (
    df.groupby('category')
      .agg(
          revenue=('net_revenue', 'sum'),
          revenue_share_pct=('net_revenue', lambda s: s.sum() / df['net_revenue'].sum() * 100),
          stockout_risk_rate=('stockout_risk_flag', 'mean'),
          overstock_rate=('overstock_flag', 'mean'),
          lost_revenue=('lost_revenue_from_stockouts', 'sum'),
      )
      .sort_values('revenue', ascending=False)
)
category_summary
"""

    code_chart_1 = """
monthly = (
    df.loc[df['date'] < df['date'].max().to_period('M').to_timestamp()]
      .groupby('month')['net_revenue']
      .sum()
      .reset_index()
)
fig, ax = plt.subplots(figsize=(12, 5))
ax.plot(monthly['month'], monthly['net_revenue'], color='#0B5CAD', linewidth=2.5)
ax.set_title('Revenue Trend (Full Months Only)')
ax.set_ylabel('Net Revenue')
ax.yaxis.set_major_formatter(currency_fmt)
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='y', linestyle='--', alpha=0.2)
plt.show()
"""

    code_chart_2 = """
fig, ax = plt.subplots(figsize=(10, 5))
sns.barplot(
    data=category_summary.reset_index(),
    x='category',
    y='revenue',
    color='#1F3A5F',
    ax=ax
)
ax.set_title('Category Contribution to Revenue')
ax.set_ylabel('Net Revenue')
ax.yaxis.set_major_formatter(currency_fmt)
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='y', linestyle='--', alpha=0.2)
plt.show()
"""

    code_chart_3 = """
sku_summary = (
    df.groupby(['product_id', 'category'])
      .agg(
          revenue=('net_revenue', 'sum'),
          avg_daily_velocity=('sku_velocity_30d', 'mean'),
          avg_days_cover=('days_of_cover', 'mean'),
          lost_revenue=('lost_revenue_from_stockouts', 'sum'),
          volatility=('demand_cv_30d', 'mean'),
      )
      .reset_index()
      .sort_values('revenue', ascending=False)
)
sku_summary['revenue_share_pct'] = sku_summary['revenue'] / sku_summary['revenue'].sum() * 100
sku_summary['cum_share_pct'] = sku_summary['revenue_share_pct'].cumsum()

fig, ax1 = plt.subplots(figsize=(12, 5))
ax1.bar(sku_summary['product_id'], sku_summary['revenue_share_pct'], color='#457B9D')
ax1.set_ylabel('Revenue Share %')
ax2 = ax1.twinx()
ax2.plot(sku_summary['product_id'], sku_summary['cum_share_pct'], color='#E76F51', marker='o')
ax2.set_ylabel('Cumulative Share %')
ax2.axhline(80, color='#E76F51', linestyle='--')
ax1.set_title('SKU Revenue Concentration')
ax1.spines[['top']].set_visible(False)
ax2.spines[['top']].set_visible(False)
plt.show()
"""

    code_chart_4 = """
risk_matrix = (
    df.groupby(['product_id', 'category'])
      .agg(
          avg_days_cover=('days_of_cover', 'mean'),
          avg_daily_velocity=('sku_velocity_30d', 'mean'),
          inventory_value_at_risk=('inventory_value_at_risk', 'sum'),
          lost_revenue=('lost_revenue_from_stockouts', 'sum')
      )
      .reset_index()
)

fig, ax = plt.subplots(figsize=(11, 6))
scatter = ax.scatter(
    risk_matrix['avg_days_cover'],
    risk_matrix['avg_daily_velocity'],
    s=risk_matrix['lost_revenue'] / 2500,
    c=risk_matrix['inventory_value_at_risk'],
    cmap='RdYlBu_r',
    alpha=0.8,
    edgecolor='black',
    linewidth=0.3,
)
ax.axvline(2, linestyle='--', color='#D62828')
ax.axvline(3, linestyle='--', color='#F4A261')
ax.set_title('Inventory Risk Matrix')
ax.set_xlabel('Average Days of Cover')
ax.set_ylabel('Average Daily Velocity')
for _, row in risk_matrix.nlargest(6, 'inventory_value_at_risk').iterrows():
    ax.text(row['avg_days_cover'], row['avg_daily_velocity'], row['product_id'], fontsize=9)
fig.colorbar(scatter, ax=ax)
plt.show()
"""

    code_chart_5 = """
reorder_recommendations = (
    df.groupby(['store_id', 'product_id', 'category'])
      .agg(
          reorder_qty=('recommended_reorder_qty', 'mean'),
          lead_time_exposure=('lead_time_exposure_value', 'sum'),
          lost_revenue=('lost_revenue_from_stockouts', 'sum'),
          avg_days_cover=('days_of_cover', 'mean')
      )
      .reset_index()
      .sort_values(['lead_time_exposure', 'reorder_qty'], ascending=False)
)

reorder_recommendations.head(10)
"""

    code_insights = """
insight_pack = pd.DataFrame({
    'Insight': [
        'Top category by revenue',
        'Top SKU by revenue',
        'Highest lost revenue SKU',
        'Category with highest stockout risk rate',
        'Category with highest overstock rate'
    ],
    'Value': [
        category_summary['revenue'].idxmax(),
        sku_summary.iloc[0]['product_id'],
        sku_summary.sort_values('lost_revenue', ascending=False).iloc[0]['product_id'],
        category_summary['stockout_risk_rate'].idxmax(),
        category_summary['overstock_rate'].idxmax()
    ]
})
insight_pack
"""

    md_storytelling = """
## Management Interpretation

### Commercial Performance
Revenue is diversified across the 20-product assortment, but category leadership is not evenly distributed. The leading categories are carrying the topline while slower categories absorb similar inventory pressure with less commercial payback.

### Inventory Health
The network is structurally lean. Realized stockouts are low, but the share of days with less than two days of cover is materially high. That indicates the business is frequently operating with little protection against demand spikes or supply delay.

### Revenue Leakage
Revenue leakage is driven more by demand not fully converted than by excess markdowning. That points leadership toward replenishment accuracy, service-level buffers, and SKU prioritization rather than broad-based discount expansion.

### Operating Model
The raw data contains unstable category and region assignments. In a real production environment, master-data controls should be remediated before using these fields in performance scorecards or incentive reporting.
"""

    md_next_steps = """
## Recommended Actions

1. Tighten replenishment guardrails for high-velocity SKUs with persistent sub-two-day cover.
2. Prioritize lead-time exposure reduction on the top reorder candidates before expanding inventory broadly.
3. Use category-level service targets so the highest revenue categories receive differentiated protection.
4. Introduce a governed product master and store master to eliminate inconsistent dimension mapping.
5. Add margin, supplier, and lead-time fields in the next data iteration to unlock more realistic working-capital and procurement analytics.
"""

    nb = nbf.v4.new_notebook()
    nb["cells"] = [
        nbf.v4.new_markdown_cell(md_intro),
        nbf.v4.new_code_cell(code_setup),
        nbf.v4.new_markdown_cell(md_audit),
        nbf.v4.new_code_cell(code_profile),
        nbf.v4.new_markdown_cell(md_kpis),
        nbf.v4.new_code_cell(code_kpi_block),
        nbf.v4.new_markdown_cell(md_findings),
        nbf.v4.new_code_cell(code_eda),
        nbf.v4.new_code_cell(code_chart_1),
        nbf.v4.new_code_cell(code_chart_2),
        nbf.v4.new_code_cell(code_chart_3),
        nbf.v4.new_code_cell(code_chart_4),
        nbf.v4.new_code_cell(code_chart_5),
        nbf.v4.new_code_cell(code_insights),
        nbf.v4.new_markdown_cell(md_storytelling),
        nbf.v4.new_markdown_cell(md_next_steps),
    ]

    client = NotebookClient(
        nb,
        timeout=600,
        kernel_name="python3",
        resources={"metadata": {"path": str(paths["notebooks"])}},
    )
    client.execute()
    with notebook_path.open("w", encoding="utf-8") as f:
        nbf.write(nb, f)


def build_sql(paths: dict[str, Path]) -> None:
    schema_sql = """-- Retail Inventory & Demand Analytics Dashboard
-- Target dialect: PostgreSQL / ANSI SQL

DROP TABLE IF EXISTS retail_inventory_raw;
DROP TABLE IF EXISTS retail_inventory_cleaned;

CREATE TABLE retail_inventory_raw (
    date DATE NOT NULL,
    store_id VARCHAR(10) NOT NULL,
    product_id VARCHAR(10) NOT NULL,
    category VARCHAR(50) NOT NULL,
    region VARCHAR(50) NOT NULL,
    inventory_level INTEGER NOT NULL,
    units_sold INTEGER NOT NULL,
    units_ordered INTEGER NOT NULL,
    demand_forecast NUMERIC(12, 2) NOT NULL,
    price NUMERIC(12, 2) NOT NULL,
    discount NUMERIC(5, 2) NOT NULL,
    weather_condition VARCHAR(30) NOT NULL,
    holiday_promotion INTEGER NOT NULL,
    competitor_pricing NUMERIC(12, 2) NOT NULL,
    seasonality VARCHAR(20) NOT NULL
);

CREATE TABLE retail_inventory_cleaned (
    date DATE NOT NULL,
    store_id VARCHAR(10) NOT NULL,
    product_id VARCHAR(10) NOT NULL,
    category VARCHAR(50) NOT NULL,
    region VARCHAR(50) NOT NULL,
    inventory_level INTEGER NOT NULL,
    units_sold INTEGER NOT NULL,
    units_ordered INTEGER NOT NULL,
    demand_forecast NUMERIC(12, 2) NOT NULL,
    price NUMERIC(12, 2) NOT NULL,
    discount NUMERIC(5, 2) NOT NULL,
    weather_condition VARCHAR(30) NOT NULL,
    holiday_promotion INTEGER NOT NULL,
    competitor_pricing NUMERIC(12, 2) NOT NULL,
    seasonality VARCHAR(20) NOT NULL,
    source_category VARCHAR(50) NOT NULL,
    source_region VARCHAR(50) NOT NULL,
    demand_forecast_raw NUMERIC(12, 2) NOT NULL,
    discount_rate NUMERIC(8, 4) NOT NULL,
    gross_sales NUMERIC(18, 2) NOT NULL,
    net_price NUMERIC(12, 2) NOT NULL,
    net_revenue NUMERIC(18, 2) NOT NULL,
    markdown_value NUMERIC(18, 2) NOT NULL,
    ending_inventory_units INTEGER NOT NULL,
    inventory_position_units INTEGER NOT NULL,
    inventory_value NUMERIC(18, 2) NOT NULL,
    gross_inventory_value NUMERIC(18, 2) NOT NULL,
    forecast_error_units NUMERIC(12, 2) NOT NULL,
    abs_forecast_error_units NUMERIC(12, 2) NOT NULL,
    price_index_vs_competitor NUMERIC(12, 4) NOT NULL,
    competitive_gap_pct NUMERIC(12, 4) NOT NULL,
    is_discounted INTEGER NOT NULL,
    month DATE NOT NULL,
    quarter VARCHAR(10) NOT NULL,
    year INTEGER NOT NULL,
    month_name VARCHAR(3) NOT NULL,
    week_start DATE NOT NULL,
    day_name VARCHAR(12) NOT NULL,
    sku_velocity_7d NUMERIC(12, 2),
    sku_velocity_30d NUMERIC(12, 2),
    rolling_30d_units_sold NUMERIC(12, 2),
    demand_volatility_30d NUMERIC(12, 2),
    demand_cv_30d NUMERIC(12, 4),
    forecast_accuracy_pct NUMERIC(12, 4),
    lead_time_days_assumed INTEGER NOT NULL,
    safety_stock_units NUMERIC(12, 2),
    reorder_point_units NUMERIC(12, 2),
    recommended_reorder_qty NUMERIC(12, 2),
    days_of_cover NUMERIC(12, 2),
    realized_stockout_flag INTEGER NOT NULL,
    stockout_risk_flag INTEGER NOT NULL,
    overstock_flag INTEGER NOT NULL,
    dead_stock_flag INTEGER NOT NULL,
    unmet_demand_units NUMERIC(12, 2) NOT NULL,
    lost_revenue_from_stockouts NUMERIC(18, 2) NOT NULL,
    lead_time_exposure_units NUMERIC(12, 2) NOT NULL,
    lead_time_exposure_value NUMERIC(18, 2) NOT NULL,
    overstock_units NUMERIC(12, 2) NOT NULL,
    overstock_value NUMERIC(18, 2) NOT NULL,
    inventory_value_at_risk NUMERIC(18, 2) NOT NULL,
    inventory_health_segment VARCHAR(20) NOT NULL,
    velocity_segment VARCHAR(20) NOT NULL,
    volatility_segment VARCHAR(20) NOT NULL
);

CREATE INDEX idx_cleaned_date ON retail_inventory_cleaned(date);
CREATE INDEX idx_cleaned_store_product ON retail_inventory_cleaned(store_id, product_id);
CREATE INDEX idx_cleaned_category ON retail_inventory_cleaned(category);
"""

    business_queries_sql = """-- Executive KPI Summary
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
"""

    dashboard_spec = """# Power BI Dashboard Specification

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
"""

    (paths["sql"] / "schema.sql").write_text(schema_sql, encoding="utf-8")
    (paths["sql"] / "business_queries.sql").write_text(
        business_queries_sql, encoding="utf-8"
    )
    (paths["dashboard"] / "retail_inventory_dashboard_spec.md").write_text(
        dashboard_spec, encoding="utf-8"
    )


def build_executive_summary(
    paths: dict[str, Path],
    metadata: dict[str, object],
    kpis: dict[str, float],
    tables: dict[str, pd.DataFrame],
) -> None:
    top_category = tables["category_summary"].iloc[0]
    top_sku = tables["sku_summary"].iloc[0]
    risk_sku = tables["sku_summary"].sort_values("lost_revenue", ascending=False).iloc[0]
    low_cover = tables["reorder_table"].head(10)
    priority_table = low_cover[
        ["store_id", "product_id", "category", "lead_time_exposure"]
    ].head(5).copy()
    priority_table["lead_time_exposure"] = priority_table["lead_time_exposure"].map(
        lambda x: f"{x:,.2f}"
    )

    summary = f"""# Executive Summary

## Key Findings
- The business delivered `{currency_formatter(kpis["total_revenue"])}` in net revenue on `{kpis["units_sold"]:,.0f}` units sold across `{metadata["stores"]}` stores and `{metadata["products"]}` products.
- `{top_category["category"]}` is the highest-value category, contributing `{top_category["revenue_share_pct"]:.1f}%` of revenue.
- `{top_sku["product_id"]}` is the top revenue SKU, while `{risk_sku["product_id"]}` carries the highest revenue leakage from unmet demand.
- The inventory network is highly lean: annualized turnover is `{kpis["inventory_turnover_ratio"]:.1f}x` with DIO of `{kpis["days_inventory_outstanding"]:.2f}` days.

## Business Risks
- Analytic stockout risk exposure is elevated at `{kpis["stockout_risk_rate"]:.1f}%` of store-SKU-days, indicating the network frequently operates below a two-day cover threshold.
- Inventory value at risk totals `{currency_formatter(kpis["inventory_value_at_risk"])}`, driven by a mix of localized overstock and dead-stock pockets.
- Estimated lost revenue from stockouts is `{currency_formatter(kpis["lost_revenue_from_stockouts"])}`, while markdown cost totals `{currency_formatter(kpis["markdown_cost"])}`.
- Raw-data governance is weak: all products and stores show inconsistent category and region assignments in the source file, creating reporting-control risk.

## Financial Impact
- Revenue recovery opportunity from stock-constrained demand is approximately `{currency_formatter(kpis["lost_revenue_from_stockouts"])}` over the analysis horizon.
- Lead-time exposure totals `{currency_formatter(kpis["supplier_lead_time_impact"])}` under a two-day replenishment assumption, highlighting the value of differentiated service levels for high-velocity SKUs.
- Dead stock is limited as a percentage of total inventory value at `{kpis["dead_stock_pct"]:.2f}%`, but the absolute capital tied in non-productive positions remains material.

## Operational Inefficiencies
- Restock efficiency is `{kpis["restock_efficiency"]:.1f}%`, which implies order quantities often diverge from analytically recommended replenishment levels.
- Reorder triggers occur on `{kpis["reorder_frequency"]:.1f}%` of observations, suggesting planners are managing a structurally tight network.
- Forecast accuracy averages `{kpis["forecast_accuracy_pct"]:.1f}%`, leaving room to refine demand sensing for volatile SKUs.

## Recommendations
1. Protect the highest-value categories with formal minimum-cover guardrails and exception alerts.
2. Prioritize the top lead-time exposure SKUs for immediate replenishment redesign and vendor follow-up.
3. Reduce localized overstock by rebalancing inventory across stores before applying additional markdowns.
4. Establish a governed product master and store master before scaling category or region scorecards.
5. Extend the data model with margin, supplier, and actual lead-time fields to support more realistic working-capital optimization.

## Next Steps
- Build the Power BI dashboard from the provided specification and cleaned analytical layer.
- Productionize the SQL views as a semantic model feeding executive KPI cards and planner worklists.
- Add service-level targets by category and alerting for stockout-risk SKUs.
- Validate the two-day lead-time assumption with supply chain stakeholders and run scenario analysis.

## Priority Reorder Focus
{dataframe_to_markdown_like(priority_table)}
"""

    (paths["reports"] / "executive_summary.md").write_text(summary, encoding="utf-8")


def build_readme(
    paths: dict[str, Path],
    metadata: dict[str, object],
    kpis: dict[str, float],
    tables: dict[str, pd.DataFrame],
) -> None:
    top_category = tables["category_summary"].iloc[0]
    top_sku = tables["sku_summary"].iloc[0]
    risk_sku = tables["sku_summary"].sort_values("lost_revenue", ascending=False).iloc[0]

    readme = f"""# Retail Inventory & Demand Analytics Dashboard

Business-first retail analytics case study built to reflect the standard of a senior data analyst engagement for leadership, category management, and supply chain stakeholders.

## Business Problem
Retail leadership needs a decision-ready view of revenue performance, demand behavior, stock health, and replenishment effectiveness. The raw dataset captures operational activity at a daily store-SKU level, but it does not yet answer the questions executives actually care about:

- Which products and categories drive revenue?
- Where is the network most exposed to stockouts?
- Which SKUs are overstocked and tying up capital?
- How much revenue is leaking because inventory is not aligned to demand?
- What actions should category managers and planners take next?

## Objective
Transform the provided inventory dataset into a professional analytics deliverable with:

- A cleaned analytical layer
- Business-grade KPI engineering
- Executive-style EDA and stakeholder storytelling
- Interview-quality SQL
- A Power BI dashboard blueprint
- An executive summary written for leadership, not for a classroom

## Dataset
- Source file: `Data/raw/retail_store_inventory_data.csv`
- Analytical horizon: `{metadata["date_min"]}` to `{metadata["date_max"]}`
- Grain: daily store-SKU snapshot
- Volume: `{metadata["shape"][0]:,}` rows, `{metadata["raw_columns"]}` raw columns, `{metadata["shape"][1]}` analytical columns after feature engineering
- Scope: `{metadata["stores"]}` stores, `{metadata["products"]}` products, `{metadata["categories"]}` standardized categories

## Methodology
1. Audit the raw file for schema issues, business logic breaks, nulls, duplicates, and inconsistent dimensions.
2. Standardize category and region assignments using modal master mappings.
3. Clean negative demand forecasts and engineer business-ready inventory and demand features.
4. Calculate executive KPIs covering commercial, inventory, demand, and replenishment performance.
5. Build visual narratives that answer business questions rather than generic exploratory plots.
6. Package the work into a notebook, SQL layer, report, dashboard specification, and cleaned data outputs.

## KPI Stack
- Total Revenue: `{currency_formatter(kpis["total_revenue"])}`
- Gross Sales: `{currency_formatter(kpis["gross_sales"])}`
- Units Sold: `{kpis["units_sold"]:,.0f}`
- Revenue per SKU: `{currency_formatter(kpis["revenue_per_sku"])}`
- Average Selling Price: `{currency_formatter(kpis["avg_selling_price"])}`
- Inventory Turnover Ratio: `{kpis["inventory_turnover_ratio"]:.1f}x`
- DIO: `{kpis["days_inventory_outstanding"]:.2f}` days
- Stockout Risk Rate: `{kpis["stockout_risk_rate"]:.1f}%`
- Overstock Rate: `{kpis["overstock_rate"]:.1f}%`
- Dead Stock %: `{kpis["dead_stock_pct"]:.2f}%`
- Average Daily Inventory Value: `{currency_formatter(kpis["avg_daily_inventory_value"])}`
- Inventory Value at Risk: `{currency_formatter(kpis["inventory_value_at_risk"])}`
- Lost Revenue from Stockouts: `{currency_formatter(kpis["lost_revenue_from_stockouts"])}`
- Restock Efficiency: `{kpis["restock_efficiency"]:.1f}%`

## Key Insights
- `{top_category["category"]}` is the strongest category, contributing `{top_category["revenue_share_pct"]:.1f}%` of total revenue.
- `{top_sku["product_id"]}` is the top revenue SKU, but `{risk_sku["product_id"]}` contributes the largest stockout-driven revenue leakage.
- The assortment is revenue-diversified rather than winner-take-all, which means service-level discipline matters across the full SKU set.
- Inventory runs extremely lean: realized stockouts are low, but risk exposure is high when measured as less than two days of cover.
- Inventory value at risk is concentrated in a smaller subset of overstocked and dead-stock positions rather than being evenly distributed.

## Business Recommendations
1. Set service-level thresholds by category and create exception alerts for sub-two-day cover positions.
2. Reprioritize replenishment for the highest lead-time exposure SKUs before expanding broad inventory investment.
3. Rebalance localized overstock inventory to reduce tied-up capital and markdown dependency.
4. Remediate master-data governance for category and region before using those fields in official scorecards.
5. Extend the data model with margin and supplier lead-time data for stronger working-capital and procurement analytics.

## Dashboard Preview
Dashboard wireframe and analytical visuals are included in [`visuals/`](./visuals):

- `dashboard_blueprint.png`
- `revenue_trend.png`
- `category_contribution.png`
- `sku_pareto.png`
- `inventory_risk_matrix.png`
- `category_demand_heatmap.png`
- `reorder_priority.png`

The Power BI dashboard design specification is available in [`dashboard/retail_inventory_dashboard_spec.md`](./dashboard/retail_inventory_dashboard_spec.md).

## Tools Used
- Python: `pandas`, `numpy`, `matplotlib`, `seaborn`, `nbformat`, `nbclient`
- SQL: PostgreSQL-style analytical SQL
- BI Design: Power BI dashboard specification
- Documentation: Markdown for executive reporting and repository storytelling

## Project Structure
```text
retail-inventory-demand-analytics/
├── data/
│   ├── raw/
│   └── cleaned/
├── notebooks/
│   └── retail_inventory_analysis.ipynb
├── sql/
│   ├── schema.sql
│   └── business_queries.sql
├── dashboard/
│   └── retail_inventory_dashboard_spec.md
├── reports/
│   └── executive_summary.md
├── visuals/
├── README.md
└── requirements.txt
```

## Repository Outputs
- Cleaned analytical dataset in `data/cleaned/retail_inventory_cleaned.csv`
- Executed analysis notebook in `notebooks/retail_inventory_analysis.ipynb`
- SQL schema and business query pack in `sql/`
- Executive summary in `reports/executive_summary.md`
- Dashboard blueprint and chart assets in `visuals/`

## Why This Project Reads Like Real Analytics Work
- It frames the dataset as an operating model problem, not a charting exercise.
- It documents assumptions and data quality limitations before drawing conclusions.
- It focuses on revenue, inventory risk, and leadership decisions instead of notebook theatrics.
- It produces assets a recruiter or hiring manager can scan quickly and map to real analyst responsibilities.
"""

    (ROOT / "README.md").write_text(readme, encoding="utf-8")


def build_requirements() -> None:
    requirements = """pandas>=2.3.3
numpy>=2.4.2
matplotlib>=3.10.9
seaborn>=0.13.2
nbformat>=5.10.4
nbclient>=0.10.2
ipykernel>=6.29.5
pillow>=11.3.0
"""
    (ROOT / "requirements.txt").write_text(requirements, encoding="utf-8")


def main() -> None:
    paths = setup_directories()
    df, metadata = load_and_prepare()
    kpis = build_kpis(df)
    tables = build_summary_tables(df)
    save_cleaned_data(paths, df, tables)
    build_visuals(paths, df, tables)
    build_notebook(paths, metadata, kpis, tables)
    build_sql(paths)
    build_executive_summary(paths, metadata, kpis, tables)
    build_readme(paths, metadata, kpis, tables)
    build_requirements()


if __name__ == "__main__":
    main()
