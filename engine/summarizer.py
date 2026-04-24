"""Claude call #3 — result summarizer: convert a DataFrame result to plain English."""

from __future__ import annotations
import pandas as pd
import anthropic

MODEL = "claude-opus-4-7"
MAX_PREVIEW_ROWS = 50


def _df_to_markdown(df: pd.DataFrame) -> str:
    if df.empty:
        return "(No results returned)"
    preview = df.head(MAX_PREVIEW_ROWS)
    return preview.to_markdown(index=False)


def summarize_result(
    user_question: str,
    plan: dict,
    df: pd.DataFrame,
    system_context: str,
    client: anthropic.Anthropic,
) -> str:
    """
    Call Claude to produce a plain-English summary of query results.
    Returns the summary string.
    """
    table_md = _df_to_markdown(df)
    total_rows = len(df)
    shown_rows = min(total_rows, MAX_PREVIEW_ROWS)

    prompt = f"""User question: {user_question}

Query intent: {plan.get('intent', '')}

Query result ({shown_rows} of {total_rows} rows shown):
{table_md}

Provide a clear, concise answer to the user's question based on this data.
- Lead with the direct answer / key insight.
- Include specific numbers and names from the data.
- If the result has many rows, summarize the top findings.
- Keep it under 200 words.
- Do not mention SQL, DuckDB, or internal system details.
"""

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
                    "You are a business analyst assistant for a price parity intelligence system. "
                    "Summarize query results in plain English for a non-technical business user. "
                    "IC = Flipkart (competitor), SD = Snapdeal (our platform)."
                ),
            },
        ],
        messages=[{"role": "user", "content": prompt}],
    )

    return "".join(b.text for b in response.content if hasattr(b, "text")).strip()
