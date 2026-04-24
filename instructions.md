# Natural Language Query Engine for Parquet Files – Project Brief

## Goal
Build a local natural language querying interface over a small set of Parquet files. Users should be able to ask questions in plain English and get back accurate, summarized answers derived from the data.

## Stack
- **Language:** Python
- **Parquet / SQL engine:** DuckDB
- **LLM:** Claude API via `anthropic` SDK
- **Interface:** CLI or simple Gradio/Streamlit UI
- **Config:** `.env` file with `ANTHROPIC_API_KEY`, loaded via `python-dotenv`
- **Fuzzy matching:** `rapidfuzz`
- **Time parsing:** `dateparser`

---

## Architecture / Query Flow

```
User Query
   ↓
Preprocessing
  - Fuzzy match categorical values
  - Time expression parsing ("last week" → actual dates)
   ↓
Query Planner (Claude call #1)
  - Extracts intent, metrics, filters, group_by as structured JSON
  - Selects only relevant tables/columns (avoids full schema exposure)
   ↓
SQL Generator (Claude call #2)
  - Generates SQL using the plan + pruned schema
   ↓
DuckDB Execution
   ↓
Error Repair Loop (if SQL fails)
  - Sends error + available columns back to Claude for a targeted fix
   ↓
Result Summarizer (Claude call #3)
  - Returns a plain-English answer, not just a raw table
   ↓
User
```

---

## Key Components

### 1. Semantic Layer
- Maintain a `schema_meta.yaml` that maps each column to a human-readable description, purpose, and business rules (e.g. units, exclusions, valid value ranges)
- Injected into Claude prompts so the LLM understands column *intent*, not just column names

### 2. Metrics / Views Layer
- Pre-define computed columns and business metrics as DuckDB views at startup (e.g. `price_diff = competitor_price - our_price`)
- Expose these enriched views to Claude rather than raw tables — keeps LLM math out of the loop

### 3. Categorical Fuzzy Matching
- At startup, scan low-cardinality columns (seller name, city, category, etc.) and build a value catalogue
- Use `rapidfuzz` to match user input pre-LLM with a confidence threshold (e.g. 85%)
- If confidence is below threshold, pass the top candidates to Claude to resolve — prevents silent wrong mappings

### 4. Time Parsing
- Resolve relative time expressions ("last 7 days", "recent", "past month") using `dateparser` before the query reaches Claude
- Inject resolved date ranges directly into the query plan

### 5. Schema Pruning
- Don't send the full schema on every call
- Query planner step first identifies relevant tables/columns; SQL generation uses only those

### 6. SQL Repair Loop
- On execution failure, send structured feedback to Claude: the failed SQL, the error message, and the available column names
- Retry once with this context before surfacing an error to the user

### 7. Data Profiling at Startup
- Compute and cache: date ranges, distinct values for key categoricals, null % per column
- Inject a short data summary into prompts to help Claude reason correctly (e.g. "Data range: Jan–Apr 2026, Top sellers: X, Y, Z")

### 8. Conversation Memory (Structured)
- Store last query's filters, metrics, and group-by as a JSON state object
- Use this to resolve follow-up queries ("what about Flipkart?") cleanly, without passing raw chat history

---

## Out of Scope (for now)
- Authentication / multi-user support
- Large-scale or distributed files
- Non-Parquet formats
- Result caching (add later if needed)