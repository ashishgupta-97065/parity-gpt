"""Catalogue builder — scans Parquet views and writes catalogue JSON files.

catalogue.json         — all scanned columns (for your reference)
catalogue_filtered.json — only low-cardinality columns (≤ FILTERED_MAX values);
                          this is what gets injected into Claude's system prompt.
"""

from __future__ import annotations
import json
from pathlib import Path
import duckdb

CATALOGUE_PATH          = Path(__file__).parent.parent / "catalogue.json"
CATALOGUE_FILTERED_PATH = Path(__file__).parent.parent / "catalogue_filtered.json"

# Columns included in the filtered catalogue sent to Claude
FILTERED_MAX = 300

_SCAN_TARGETS: list[tuple[str, str]] = [
    ("seller_map",  "kam"),
    ("seller_map",  "bu_head"),
    ("sd_products", "category_name"),
    ("sd_products", "subcategory_name"),
    ("ic_products", "Super_Category_Name"),
    ("ic_products", "City"),
    ("seller_map",  "seller_name"),
    ("ic_products", "Seller_Name"),
    ("ic_products", "Category_name"),
    ("sd_products", "brand_name"),
]

_catalogue: dict[str, list[str]] = {}
_catalogue_filtered: dict[str, list[str]] = {}


def build_catalogue(con: duckdb.DuckDBPyConnection) -> None:
    """Scan all columns, write catalogue.json and catalogue_filtered.json."""
    seen: dict[str, set[str]] = {}
    for view, col in _SCAN_TARGETS:
        # Use "view.col" as key so same column name from different views stays separate
        key = f"{view}.{col}"
        rows = con.execute(
            f"SELECT DISTINCT {col} FROM {view} WHERE {col} IS NOT NULL"
        ).fetchall()
        values = {r[0].strip() for r in rows if r[0] and r[0].strip()}
        seen.setdefault(key, set()).update(values)

    for key, vals in seen.items():
        _catalogue[key] = sorted(vals)

    for key, vals in _catalogue.items():
        if len(vals) <= FILTERED_MAX:
            _catalogue_filtered[key] = vals

    CATALOGUE_PATH.write_text(
        json.dumps(_catalogue, indent=2, ensure_ascii=False)
    )
    CATALOGUE_FILTERED_PATH.write_text(
        json.dumps(_catalogue_filtered, indent=2, ensure_ascii=False)
    )


def get_catalogue() -> dict[str, list[str]]:
    return _catalogue


def get_filtered_catalogue() -> dict[str, list[str]]:
    return _catalogue_filtered
