# Parity GPT — Implementation Plan

## Launch Instructions

```bash
# All commands run inside WSL (Ubuntu)
cd /home/ag/Rhobots_WSL/Snapdeal/Parity_GPT

# First time only — create venv and install dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Launch the Gradio app
.venv/bin/python3 app.py
```

Then open **http://localhost:7860** in your browser.

Startup takes ~5 seconds (DuckDB loads Parquet files, builds catalogue, profiles data).

---

## Architecture

```
User Query
   ↓
Preprocessing
  - dateparser: "last 7 days" → concrete date range      no AI
   ↓
Claude Call #1 — Query Planner                           AI (claude-opus-4-7)
  Input:  question + schema + catalogue + memory hint
  Output: structured JSON {intent, metrics, filters, group_by, tables}
   ↓
Claude Call #2 — SQL Generator                           AI (claude-opus-4-7)
  Input:  plan JSON + pruned schema
  Output: DuckDB SELECT statement
   ↓
DuckDB Execution                                         no AI
  On failure → Claude Call #2b repair (same model)
   ↓
Claude Call #3 — Summarizer                              AI (claude-opus-4-7)
  Input:  question + result DataFrame
  Output: plain English answer
   ↓
Gradio UI
```

---

## Component Status

### 1. Semantic Layer — `schema_meta.yaml` ✅
- Human-readable descriptions for all 6 views and their columns
- Business rules for `price_diff` and `parity_gap_pct`
- Injected raw (full YAML text) into Claude's system prompt

### 2. DuckDB Views — `engine/loader.py` ✅
Six views created at startup over four Parquet files:

| View | Source | Purpose |
|---|---|---|
| `ic_products` | ic_01 + ic_02 parquet (UNION) | Flipkart listings, prices cast to DOUBLE |
| `sd_products` | sd_seller_product_mapping.parquet | Snapdeal listings + sales velocity |
| `seller_map` | sd_ic_seller_mapping.parquet | SD↔IC seller mapping + KAM/BU metadata |
| `product_map` | sd_ic_product_mapping.parquet | Flipkart URL ↔ Snapdeal POG pairs |
| `seller_parity` | JOIN seller_map + sd_products | Seller-level parity view |
| `ic_product_parity` | JOIN product_map + sd_products + ic_products | Product-level price diff (price_diff, parity_gap_pct) |

### 3. Catalogue — `engine/fuzzy.py` ✅
Scans 10 columns at startup, writes two files:

| File | Contents | Used by |
|---|---|---|
| `catalogue.json` | All 10 columns (11k seller names, 5k brands, etc.) | Your reference only |
| `catalogue_filtered.json` | Columns with ≤300 values only | Injected into Claude system prompt |

**Filtered catalogue sent to Claude (6 columns):**
- `kam` (61 KAM names) — so "bheem" → `BHEEM`, "puneet" → `PUNEET KUMAR`
- `bu_head` (5 names)
- `category_name` (56 SD categories)
- `subcategory_name` (293 subcategories) — so "sarees" → `Sarees`
- `Super_Category_Name` (39 IC categories)
- `City` (1 — `GUWAHATI`)

For high-cardinality columns (seller names 11k, brands 5k): Claude uses `ILIKE '%value%'` — no catalogue needed.

**No rapidfuzz.** Claude reads the exact value lists and does the matching itself using language understanding. More robust than string matching (handles synonyms, abbreviations, intent).

### 4. System Context — `engine/loader.py` ✅
Built at startup, prompt-cached for 1 hour. Contains:
- Data summary (row counts, scrape date range, null rates per key column)
- Business context (IC = Flipkart, SD = Snapdeal, price_diff definition)
- Full `schema_meta.yaml` text
- `catalogue_filtered.json` values inline

### 5. Prompt Caching ✅
All 4 Claude calls carry `cache_control: {type: "ephemeral", ttl: "1h"}` on the system context block. After the first call, all subsequent calls within 1 hour pay ~10% of normal input token cost for the large stable context.

Files: `planner.py`, `sql_gen.py`, `executor.py`, `summarizer.py`

### 6. Time Parsing — `engine/time_parser.py` ✅
Resolves relative time expressions before hitting Claude:
- Regex patterns: "last N days/weeks/months", "this week", "yesterday", "recent", "latest"
- Fallback to `dateparser` for freeform date strings
- Resolved range injected into planner prompt and merged into plan filters

### 7. Schema Pruning — `engine/sql_gen.py` ✅
`_prune_schema(plan)` returns only the views/columns in `plan["tables"]` and `plan["columns_needed"]` — reduces tokens on Claude call #2.

### 8. SQL Repair Loop — `engine/executor.py` ✅
On execution failure: captures error + available column names from all 6 views → sends to Claude → retries once. Raises `RuntimeError` if second attempt also fails.

### 9. Data Profiling — `engine/loader.py` ✅
Computed at startup, injected into cached system context:
- Row counts, scrape date ranges
- Top IC categories / sellers, top SD categories
- Null % for key columns:
  ```
  ic_price: 0.1%   ic_rating: 58.3%   sd_selling_price: 0.4%
  sd_d7_units: 87.4%   price_diff: 1.7%   kam: 11.7%
  ```

### 10. Conversation Memory — `engine/memory.py` ✅
Stores last query's intent, metrics, filters, group_by, tables, SQL, answer.

**Memory context is injected as optional context with explicit instruction:**
> "Use ONLY if the user's question is clearly a follow-up (e.g. 'what about X', 'same but for Y'). A new standalone question starts fresh."

This prevents previous query filters from bleeding into unrelated questions (bug fixed after testing).

### 11. Query Pipeline — `engine/pipeline.py` ✅
`run_query()` returns a full dict:
```python
{
  "question": str,
  "plan": dict,
  "sql": str,
  "row_count": int,
  "rows": list[dict],   # full DataFrame as records
  "answer": str,
  "elapsed_sec": float
}
```

### 12. Gradio UI — `app.py` ✅
- Chat interface
- Each answer shows SQL + row count in a collapsible block
- "Clear memory" button resets conversation state
- Example questions for quick onboarding

---

## Files
```
Parity_GPT/
├── .env                       API key
├── requirements.txt
├── schema_meta.yaml           Semantic layer (column descriptions, business rules)
├── catalogue.json             Auto-generated: all scanned columns (your reference)
├── catalogue_filtered.json    Auto-generated: low-cardinality columns sent to Claude
├── plan.md                    This file
├── test_fuzzy.py              Fuzzy catalogue test (dev utility)
├── test_queries.py            End-to-end query test (dev utility)
├── query_results_*.json       Saved query run outputs
├── app.py                     Gradio UI entry point
└── engine/
    ├── __init__.py
    ├── loader.py              DuckDB setup, views, profiling, system context builder
    ├── fuzzy.py               Catalogue builder (no rapidfuzz)
    ├── time_parser.py         Relative time → concrete dates
    ├── memory.py              Conversation state
    ├── planner.py             Claude call #1 (tool_use forced JSON plan)
    ├── sql_gen.py             Claude call #2 (DuckDB SQL generation)
    ├── executor.py            DuckDB execution + repair loop
    ├── summarizer.py          Claude call #3 (plain English answer)
    └── pipeline.py            Orchestrator
```

---

## Known Limitations
- `ic_rating` 58% null, `sd_d7_units` 87% null — sparse; Claude knows to guard these
- `seller_map.kam` 11.7% null — KAM queries exclude unmapped sellers
- Only one IC city in data (`GUWAHATI`) — city-based IC filters have limited coverage
- Memory is in-process only — restarting the app clears conversation history
- `subcategory_name = 'Sarees'` in `seller_map` is the seller's primary category, not product category — use `sd_products.subcategory_name` for product-level subcategory filters (Claude handles this via schema context)
