"""End-to-end query pipeline."""

from __future__ import annotations
import json
import os
import duckdb
import anthropic
from dotenv import load_dotenv

from .loader import create_connection, profile_data, build_system_context
from .fuzzy import build_catalogue, get_filtered_catalogue
from .time_parser import resolve_time_expression, inject_dates_into_plan
from .planner import plan_query
from .sql_gen import generate_sql
from .executor import execute_sql
from .summarizer import summarize_result
from .memory import update_state

load_dotenv()

_client: anthropic.Anthropic | None = None
_con: duckdb.DuckDBPyConnection | None = None
_system_context: str = ""


def initialize() -> str:
    global _client, _con, _system_context

    _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    _con = create_connection()
    profile = profile_data(_con)
    build_catalogue(_con)
    _system_context = build_system_context(profile, get_filtered_catalogue())

    summary_lines = [
        "System ready.",
        f"IC products: {profile['ic_products']['rows']:,} rows "
        f"(scraped {profile['ic_products']['scrape_min']} – {profile['ic_products']['scrape_max']})",
        f"SD products: {profile['sd_products']['rows']:,} rows",
        f"Seller map: {profile['seller_map']['rows']:,} sellers",
        f"Product parity map: {profile['product_map']['rows']:,} pairs",
    ]
    return "\n".join(summary_lines)


def run_query(user_question: str) -> dict:
    """
    Run one question through the full pipeline.

    Returns a dict with keys:
      question, plan, sql, rows (list of dicts), row_count, answer, elapsed_sec
    """
    if _con is None or _client is None:
        raise RuntimeError("Pipeline not initialized. Call initialize() first.")

    import time
    t0 = time.time()

    time_range = resolve_time_expression(user_question)

    plan = plan_query(user_question, _system_context, _client, time_range=time_range)
    plan = inject_dates_into_plan(plan, time_range)

    sql = generate_sql(plan, _system_context, _client)

    df, final_sql = execute_sql(sql, _con, _system_context, _client)

    answer = summarize_result(user_question, plan, df, _system_context, _client)

    update_state(
        intent=plan.get("intent", ""),
        metrics=plan.get("metrics", []),
        filters=plan.get("filters", {}),
        group_by=plan.get("group_by", []),
        tables=plan.get("tables", []),
        last_sql=final_sql,
        last_answer=answer,
    )

    return {
        "question": user_question,
        "plan": plan,
        "sql": final_sql,
        "row_count": len(df),
        "rows": json.loads(df.to_json(orient="records", date_format="iso")),
        "answer": answer,
        "elapsed_sec": round(time.time() - t0, 1),
    }
