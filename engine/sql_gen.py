"""Claude call #2 — SQL generator: produce DuckDB SQL from a query plan."""

from __future__ import annotations
import re
import yaml
from pathlib import Path
import anthropic

MODEL = "claude-opus-4-7"
SCHEMA_META_PATH = Path(__file__).parent.parent / "schema_meta.yaml"


def _prune_schema(plan: dict) -> str:
    """Return schema excerpt limited to tables/columns the plan actually needs."""
    meta = yaml.safe_load(SCHEMA_META_PATH.read_text())
    needed_tables = set(plan.get("tables", []))
    needed_cols = set(plan.get("columns_needed", []))

    lines = []
    for view_name, view_meta in meta["views"].items():
        if view_name not in needed_tables:
            continue
        lines.append(f"\n### {view_name}")
        lines.append(view_meta["description"].strip())
        if "business_rules" in view_meta:
            for rule in view_meta["business_rules"]:
                lines.append(f"  Rule: {rule}")
        lines.append("Columns:")
        for col, desc in view_meta["columns"].items():
            if not needed_cols or col in needed_cols:
                lines.append(f"  - {col}: {desc}")

    return "\n".join(lines) if lines else "(all views available)"


def _extract_sql(text: str) -> str:
    """Pull the SQL statement out of Claude's response (may be wrapped in ```sql blocks)."""
    # Try fenced code block first
    m = re.search(r"```sql\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    m = re.search(r"```\s*(SELECT.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Fallback: return the whole text stripped
    return text.strip()


def generate_sql(
    plan: dict,
    system_context: str,
    client: anthropic.Anthropic,
) -> str:
    """
    Call Claude to generate DuckDB SQL from the structured query plan.
    Returns the SQL string.
    """
    pruned_schema = _prune_schema(plan)

    prompt = f"""Query Plan:
{plan}

Relevant Schema:
{pruned_schema}

Generate a single DuckDB SQL SELECT statement that answers this query plan.
Rules:
- Use ONLY the views listed in the plan (ic_products, sd_products, seller_map, product_map, seller_parity, ic_product_parity).
- Do not CREATE or DROP anything.
- TRY_CAST is already done in the views — treat numeric columns as DOUBLE or BIGINT directly.
- Use IS NOT NULL guards where appropriate.
- Return ONLY the SQL statement, wrapped in ```sql ... ``` fences.
- If the plan has a limit, apply it. Default LIMIT 50 if none specified.
"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        thinking={"type": "adaptive"},
        system=[
            {
                "type": "text",
                "text": system_context,
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            },
            {
                "type": "text",
                "text": (
                    "You are a DuckDB SQL expert for a price parity analytics system. "
                    "Generate clean, correct DuckDB SQL given a structured query plan. "
                    "Output ONLY SQL — no explanation."
                ),
            },
        ],
        messages=[{"role": "user", "content": prompt}],
    )

    raw = "".join(b.text for b in response.content if hasattr(b, "text"))
    return _extract_sql(raw)
