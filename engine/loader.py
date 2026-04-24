"""DuckDB connection, view creation, and startup data profiling."""

import os
import json
import duckdb
import yaml
from pathlib import Path

PARQUET_DIR = Path(__file__).parent.parent / "Parquet"
SCHEMA_META_PATH = Path(__file__).parent.parent / "schema_meta.yaml"

IC_FILES = [
    str(PARQUET_DIR / "ic_seller_product_mapping-01.parquet"),
    str(PARQUET_DIR / "ic_seller_product_mapping-02.parquet"),
]
SD_PRODUCTS_FILE = str(PARQUET_DIR / "sd_seller_product_mapping.parquet")
SD_IC_SELLER_FILE = str(PARQUET_DIR / "sd_ic_seller_mapping.parquet")
SD_IC_PRODUCT_FILE = str(PARQUET_DIR / "sd_ic_product_mapping.parquet")

_CREATE_VIEWS_SQL = """
-- 1. ic_products: union of both IC parquet files, cast prices/ratings to proper types
CREATE OR REPLACE VIEW ic_products AS
SELECT
    id,
    Super_Category_Name,
    Category_name,
    Sub_Category_Name,
    Seller_Data_Name,
    Product_Sku_Id,
    Product_Sku_Name,
    Product_Sku_Url,
    TRY_CAST(Product_Rating AS DOUBLE)           AS Product_Rating,
    TRY_CAST(Product_Rating_Count AS BIGINT)     AS Product_Rating_Count,
    TRY_CAST(Product_Mrp AS DOUBLE)              AS Product_Mrp,
    TRY_CAST(Product_Price AS DOUBLE)            AS Product_Price,
    TRY_CAST(Product_Discounted_Price AS DOUBLE) AS Product_Discounted_Price,
    TRY_CAST(Product_Discount_Percent AS DOUBLE) AS Product_Discount_Percent,
    Seller_Id,
    Seller_Name,
    TRY_CAST(Seller_Rating AS DOUBLE)            AS Seller_Rating,
    TRY_CAST(Seller_Rating_Count AS BIGINT)      AS Seller_Rating_Count,
    City,
    TRY_CAST(Scrape_Date AS DATE)                AS Scrape_Date
FROM read_parquet([{ic_files}]);

-- 2. sd_products: Snapdeal product listings
CREATE OR REPLACE VIEW sd_products AS
SELECT * FROM read_parquet('{sd_products}');

-- 3. seller_map: SD ↔ IC seller mapping with business metadata
CREATE OR REPLACE VIEW seller_map AS
SELECT * FROM read_parquet('{sd_ic_seller}');

-- 4. product_map: Flipkart product URL ↔ Snapdeal POG mapping
CREATE OR REPLACE VIEW product_map AS
SELECT * FROM read_parquet('{sd_ic_product}');

-- 5. seller_parity: seller-level view (SD seller + SD products + seller_map metadata)
CREATE OR REPLACE VIEW seller_parity AS
SELECT
    sm.seller_code,
    sm.seller_name,
    sm.kam,
    sm.bu_head,
    sm.cat_manager,
    sm.category_name,
    sm.subcategory_name,
    sm.is_top_seller,
    sm.is_coldstart,
    sm.ic_seller_rating,
    sm.channel,
    sp.pog_id,
    sp.brand_name,
    sp.pt_name,
    sp.Color,
    sp.current_price,
    sp.current_selling_price,
    sp.current_discount,
    sp.current_tp,
    sp.current_seller_payable,
    sp.average_daily_units_D1,
    sp.average_daily_units_D7,
    sp.average_daily_units_D30,
    sp.rating_count,
    sp.rating_sum,
    sp.bad_rating_count,
    sp.slab
FROM seller_map sm
LEFT JOIN sd_products sp ON sm.seller_code = sp.seller_code;

-- 6. ic_product_parity: product-level SD vs IC price comparison
CREATE OR REPLACE VIEW ic_product_parity AS
SELECT
    pm.sd_pog,
    pm.sd_seller,
    pm.Flipkart_Product_URL,
    sp.current_price          AS sd_current_price,
    sp.current_selling_price  AS sd_current_selling_price,
    sp.current_discount       AS sd_discount,
    sp.brand_name,
    sp.subcategory_name,
    sp.category_name,
    ic.Product_Sku_Name       AS ic_product_name,
    ic.Product_Price          AS ic_price,
    ic.Product_Mrp            AS ic_mrp,
    ic.Product_Discount_Percent AS ic_discount_pct,
    ic.Seller_Name            AS ic_seller_name,
    ic.City                   AS ic_city,
    ic.Scrape_Date            AS ic_scrape_date,
    ic.Product_Rating         AS ic_rating,
    ic.Product_Rating_Count   AS ic_rating_count,
    (ic.Product_Price - sp.current_selling_price) AS price_diff,
    ROUND(
        (ic.Product_Price - sp.current_selling_price)
        / NULLIF(sp.current_selling_price, 0) * 100,
        2
    ) AS parity_gap_pct
FROM product_map pm
LEFT JOIN sd_products sp  ON pm.sd_pog = sp.pog_id
LEFT JOIN ic_products ic  ON pm.Flipkart_Product_URL = ic.Product_Sku_Url;
"""


def _build_view_sql() -> str:
    ic_list = ", ".join(f"'{f}'" for f in IC_FILES)
    return _CREATE_VIEWS_SQL.format(
        ic_files=ic_list,
        sd_products=SD_PRODUCTS_FILE,
        sd_ic_seller=SD_IC_SELLER_FILE,
        sd_ic_product=SD_IC_PRODUCT_FILE,
    )


def create_connection() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    con.execute(_build_view_sql())
    return con


def profile_data(con: duckdb.DuckDBPyConnection) -> dict:
    """Compute a compact data summary injected into Claude prompts."""
    profile = {}

    # IC products: date range and row count
    row = con.execute("""
        SELECT COUNT(*) as n, MIN(Scrape_Date) as min_dt, MAX(Scrape_Date) as max_dt
        FROM ic_products
    """).fetchone()
    profile["ic_products"] = {"rows": row[0], "scrape_min": str(row[1]), "scrape_max": str(row[2])}

    # SD products: row count
    row = con.execute("SELECT COUNT(*) FROM sd_products").fetchone()
    profile["sd_products"] = {"rows": row[0]}

    # seller_map: row count, top KAMs
    row = con.execute("SELECT COUNT(*) FROM seller_map").fetchone()
    top_kams = con.execute(
        "SELECT kam, COUNT(*) as n FROM seller_map GROUP BY kam ORDER BY n DESC LIMIT 5"
    ).fetchall()
    profile["seller_map"] = {
        "rows": row[0],
        "top_kams": [{"kam": r[0], "sellers": r[1]} for r in top_kams if r[0]],
    }

    # IC products: distinct super-categories
    cats = con.execute(
        "SELECT DISTINCT Super_Category_Name FROM ic_products WHERE Super_Category_Name IS NOT NULL LIMIT 20"
    ).fetchall()
    profile["super_categories"] = [r[0] for r in cats]

    # IC products: distinct top-level categories
    top_cats = con.execute(
        "SELECT Category_name, COUNT(*) n FROM ic_products GROUP BY Category_name ORDER BY n DESC LIMIT 10"
    ).fetchall()
    profile["top_ic_categories"] = [r[0] for r in top_cats if r[0]]

    # IC products: distinct seller names (top 10 by listing count)
    sellers = con.execute(
        "SELECT Seller_Name, COUNT(*) n FROM ic_products GROUP BY Seller_Name ORDER BY n DESC LIMIT 10"
    ).fetchall()
    profile["top_ic_sellers"] = [r[0] for r in sellers if r[0]]

    # SD products: distinct categories
    sd_cats = con.execute(
        "SELECT category_name, COUNT(*) n FROM sd_products GROUP BY category_name ORDER BY n DESC LIMIT 10"
    ).fetchall()
    profile["top_sd_categories"] = [r[0] for r in sd_cats if r[0]]

    # product_map: row count
    row = con.execute("SELECT COUNT(*) FROM product_map").fetchone()
    profile["product_map"] = {"rows": row[0]}

    # Null % for key columns across the main views
    null_checks = [
        ("ic_products",      "Product_Price",           "ic_price"),
        ("ic_products",      "Product_Rating",          "ic_rating"),
        ("ic_products",      "Seller_Name",             "ic_seller_name"),
        ("sd_products",      "current_selling_price",   "sd_selling_price"),
        ("sd_products",      "average_daily_units_D7",  "sd_d7_units"),
        ("ic_product_parity","price_diff",              "price_diff"),
        ("seller_map",       "kam",                     "kam"),
    ]
    null_pcts: dict[str, str] = {}
    for view, col, label in null_checks:
        try:
            r = con.execute(
                f"SELECT ROUND(100.0 * SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END) / COUNT(*), 1) "
                f"FROM {view}"
            ).fetchone()
            null_pcts[label] = f"{r[0]}%"
        except Exception:
            pass
    profile["null_pct"] = null_pcts

    return profile


def build_system_context(profile: dict, filtered_catalogue: dict | None = None) -> str:
    """Build the stable system context string that gets prompt-cached."""
    lines = [
        "# Parity GPT — System Context",
        "",
        "## Data Summary",
        f"- IC (Flipkart) products: {profile['ic_products']['rows']:,} rows, "
        f"scrape dates {profile['ic_products']['scrape_min']} to {profile['ic_products']['scrape_max']}",
        f"- SD (Snapdeal) products: {profile['sd_products']['rows']:,} rows",
        f"- Seller map: {profile['seller_map']['rows']:,} sellers",
        f"- Product parity map: {profile['product_map']['rows']:,} mapped product pairs",
        f"- Top IC sellers: {', '.join(profile['top_ic_sellers'][:5])}",
    ]
    if profile.get("null_pct"):
        null_str = ", ".join(f"{k}: {v} null" for k, v in profile["null_pct"].items())
        lines.append(f"- Null rates: {null_str}")

    lines += [
        "",
        "## Business Context",
        "IC = Flipkart (competitor). SD = Snapdeal (our platform).",
        "All prices in INR. Parity analysis: compare SD current_selling_price vs IC Product_Price.",
        "positive price_diff = IC is more expensive = SD has price parity.",
        "negative price_diff = IC is cheaper = SD is at a disadvantage.",
        "",
        "## Available Views (use ONLY these in SQL)",
        "- ic_products, sd_products, seller_map, product_map, seller_parity, ic_product_parity",
        "",
        "## Full Schema",
        SCHEMA_META_PATH.read_text(),
    ]

    if filtered_catalogue:
        lines += [
            "## Known Categorical Values",
            "Keys are 'view.column' — use each value ONLY when filtering that specific view's column. "
            "For unlisted columns (seller names, brands) use ILIKE '%value%'.",
            "",
        ]
        for key, vals in filtered_catalogue.items():
            lines.append(f"### {key} ({len(vals)} values)")
            lines.append(", ".join(f'"{v}"' for v in vals))
            lines.append("")

    return "\n".join(lines)
