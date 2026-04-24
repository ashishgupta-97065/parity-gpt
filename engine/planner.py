"""Claude call #1 — query planner: extract structured intent from natural language."""

from __future__ import annotations
import json
import anthropic
from .memory import get_state

MODEL = "claude-opus-4-7"

# Tool definition forces structured JSON output from Claude
PLAN_TOOL = {
    "name": "plan_query",
    "description": (
        "Extract the structured query plan from the user's natural language question. "
        "Always call this tool — never answer in prose."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "description": "One-sentence description of what the user wants to know.",
            },
            "metrics": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "List of numeric aggregations needed. Examples: "
                    "'AVG(price_diff)', 'COUNT(*)', 'SUM(average_daily_units_D7)', 'AVG(parity_gap_pct)'."
                ),
            },
            "filters": {
                "type": "object",
                "description": (
                    "Key-value pairs for WHERE clause filters. "
                    "Keys are column names or logical names like 'date_start', 'date_end', "
                    "'seller_name', 'category_name', 'kam', 'is_top_seller'. "
                    "Values are exact match values or lists."
                ),
            },
            "group_by": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Column names to GROUP BY.",
            },
            "order_by": {
                "type": "string",
                "description": "Optional ORDER BY clause fragment, e.g. 'price_diff DESC'.",
            },
            "limit": {
                "type": "integer",
                "description": "Optional LIMIT for results. Default to 20 if a top-N is requested.",
            },
            "tables": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "DuckDB views needed. Pick only the ones required. "
                    "Options: ic_products, sd_products, seller_map, product_map, "
                    "seller_parity, ic_product_parity."
                ),
            },
            "columns_needed": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Specific columns the SQL will reference (helps pruning).",
            },
        },
        "required": ["intent", "metrics", "filters", "group_by", "tables"],
    },
}


def plan_query(
    user_question: str,
    system_context: str,
    client: anthropic.Anthropic,
    time_range: dict | None = None,
) -> dict:
    """
    Call Claude to extract a structured query plan from the user's question.
    Returns the parsed plan dict.
    """
    mem = get_state()
    memory_snippet = mem.context_snippet()

    user_content = user_question
    if time_range:
        user_content += f"\n\n[Resolved time range: {time_range['start_date']} to {time_range['end_date']}]"
    if memory_snippet:
        user_content += (
            f"\n\n[Previous query context — use ONLY if the user's question explicitly "
            f"refers back to it (e.g. 'what about X', 'same but for Y', 'break that down by Z'). "
            f"Do NOT carry forward filters into a new standalone question:\n{memory_snippet}]"
        )

    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=[
            {
                "type": "text",
                "text": system_context,
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            },
            {
                "type": "text",
                "text": (
                    "You are a query planner for a price parity analytics system. "
                    "Your job is to parse the user's question and produce a structured query plan "
                    "by calling the plan_query tool. Be precise about which views and columns are needed. "
                    "Do not generate SQL — only the plan.\n\n"
                    "IMPORTANT: Only inherit filters from the previous query context if the user's "
                    "question is clearly a follow-up (contains words like 'same', 'also', 'what about', "
                    "'break that down', 'and for'). A new standalone question starts fresh."
                ),
            },
        ],
        tools=[PLAN_TOOL],
        tool_choice={"type": "tool", "name": "plan_query"},
        messages=[{"role": "user", "content": user_content}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "plan_query":
            return block.input

    raise RuntimeError(f"Planner returned no tool_use block. Response: {response}")
