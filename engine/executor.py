"""DuckDB SQL execution with a one-shot repair loop."""

from __future__ import annotations
import duckdb
import pandas as pd
import anthropic

MODEL = "claude-opus-4-7"
MAX_ROWS = 500  # cap result size sent to summarizer


def _get_available_columns(con: duckdb.DuckDBPyConnection) -> str:
    """Summarize available columns across all views for repair context."""
    views = ["ic_products", "sd_products", "seller_map", "product_map", "seller_parity", "ic_product_parity"]
    lines = []
    for v in views:
        try:
            cols = con.execute(f"DESCRIBE {v}").fetchall()
            col_names = [c[0] for c in cols]
            lines.append(f"{v}: {', '.join(col_names)}")
        except Exception:
            pass
    return "\n".join(lines)


def _repair_sql(
    failed_sql: str,
    error_msg: str,
    available_columns: str,
    system_context: str,
    client: anthropic.Anthropic,
) -> str:
    """Ask Claude to fix a broken SQL statement."""
    prompt = f"""The following DuckDB SQL failed:

```sql
{failed_sql}
```

Error:
{error_msg}

Available columns per view:
{available_columns}

Fix the SQL so it runs correctly. Return ONLY the corrected SQL in ```sql ... ``` fences.
"""
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=[
            {
                "type": "text",
                "text": system_context,
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            },
            {
                "type": "text",
                "text": "You are a DuckDB SQL repair expert. Fix the broken SQL. Output ONLY the corrected SQL.",
            },
        ],
        messages=[{"role": "user", "content": prompt}],
    )
    raw = "".join(b.text for b in response.content if hasattr(b, "text"))

    import re
    m = re.search(r"```sql\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    return raw.strip()


def execute_sql(
    sql: str,
    con: duckdb.DuckDBPyConnection,
    system_context: str,
    client: anthropic.Anthropic,
) -> tuple[pd.DataFrame, str]:
    """
    Execute SQL. On failure, attempt one repair via Claude then retry.

    Returns (dataframe, final_sql_used).
    Raises RuntimeError if both attempts fail.
    """
    try:
        df = con.execute(sql).df()
        return df.head(MAX_ROWS), sql
    except Exception as e:
        error_msg = str(e)

    # Repair attempt
    available_columns = _get_available_columns(con)
    fixed_sql = _repair_sql(sql, error_msg, available_columns, system_context, client)

    try:
        df = con.execute(fixed_sql).df()
        return df.head(MAX_ROWS), fixed_sql
    except Exception as e2:
        raise RuntimeError(
            f"SQL execution failed after repair attempt.\n"
            f"Original error: {error_msg}\n"
            f"Repair error: {e2}\n"
            f"Original SQL:\n{sql}\n"
            f"Repaired SQL:\n{fixed_sql}"
        )
