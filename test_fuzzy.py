"""Fuzzy matching test suite — run with .venv/bin/python3 test_fuzzy.py"""
import time
import json
from engine.loader import create_connection
from engine.fuzzy import build_catalogue, preprocess_query, get_catalogue, CATALOGUE_DUMP_PATH

print("Initializing DuckDB and building catalogue...")
con = create_connection()
build_catalogue(con)

cat = get_catalogue()
print("\n=== Catalogue sizes ===")
for col, vals in cat.items():
    print(f"  {col:30s}: {len(vals):5d} values | sample: {vals[:2]}")

print(f"\nCatalogue written to: {CATALOGUE_DUMP_PATH}")

# Show KAM names so we can verify KAM fuzzy matches
print("\n=== KAM names (all) ===")
print(", ".join(cat.get("kam", [])))

print("\n=== bu_head names ===")
print(", ".join(cat.get("bu_head", [])))

print("\n=== SD category_name (all) ===")
print(", ".join(sorted(cat.get("category_name", []))))

print("\n\n=== FUZZY MATCH TEST CASES ===\n")

cases = [
    # KAM / people names
    "which sellers managed by rahul have the worst parity",
    "show sellers under bheem with price gap",
    "how are puneet sellers doing",
    "sellers managed by anil negi",

    # Categories
    "what is parity gap for mobile phones",
    "show me sarees priced below 500",
    "top sellers in womens ethnic wear",
    "parity analysis for mens clothing",
    "electronics sellers with price gap above 10 percent",

    # Seller names
    "how is RetailNet performing on Flipkart",
    "show parity for supercomnet",

    # Cities
    "sellers fulfilling from guwahati",

    # Multi-word brand/category
    "show womens kurtas comparison",
    "fashion jewellery parity gap",

    # No match expected
    "what is the average parity gap across all products",
    "how many products have negative price diff",
]

for q in cases:
    t0 = time.time()
    result = preprocess_query(q)
    ms = int((time.time() - t0) * 1000)

    resolved = result["resolved"]
    ambiguous = result["ambiguous"]
    hints = result["hints"]

    print(f"[{ms:3d}ms] Q: {q}")
    if resolved:
        for col, val in resolved.items():
            print(f"         RESOLVED  [{col}] -> '{val}'")
    if ambiguous:
        for a in ambiguous:
            cands = " | ".join(a["candidates"])
            print(f"         AMBIGUOUS [{a['column']}] '{a['input']}' -> {cands}")
    if not resolved and not ambiguous:
        print("         (no categorical matches — passes through as-is)")
    print()

print("=== DONE ===")
