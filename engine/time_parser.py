"""Resolve relative time expressions to concrete date ranges."""

from __future__ import annotations
import re
from datetime import date, timedelta
import dateparser


def resolve_time_expression(text: str) -> dict[str, str] | None:
    """
    Scan text for relative time expressions and return resolved date range.

    Returns a dict with keys 'start_date' and 'end_date' (ISO strings),
    or None if no time expression is detected.
    """
    today = date.today()

    patterns = [
        (r"last\s+(\d+)\s+days?",           lambda m: _days_ago(today, int(m.group(1)))),
        (r"past\s+(\d+)\s+days?",           lambda m: _days_ago(today, int(m.group(1)))),
        (r"last\s+(\d+)\s+weeks?",          lambda m: _days_ago(today, int(m.group(1)) * 7)),
        (r"past\s+(\d+)\s+weeks?",          lambda m: _days_ago(today, int(m.group(1)) * 7)),
        (r"last\s+(\d+)\s+months?",         lambda m: _months_ago(today, int(m.group(1)))),
        (r"past\s+(\d+)\s+months?",         lambda m: _months_ago(today, int(m.group(1)))),
        (r"last\s+week",                    lambda m: _days_ago(today, 7)),
        (r"past\s+week",                    lambda m: _days_ago(today, 7)),
        (r"last\s+month",                   lambda m: _months_ago(today, 1)),
        (r"past\s+month",                   lambda m: _months_ago(today, 1)),
        (r"last\s+quarter",                 lambda m: _days_ago(today, 90)),
        (r"past\s+quarter",                 lambda m: _days_ago(today, 90)),
        (r"yesterday",                      lambda m: {"start_date": str(today - timedelta(1)),
                                                        "end_date": str(today - timedelta(1))}),
        (r"today",                          lambda m: {"start_date": str(today), "end_date": str(today)}),
        (r"this\s+week",                    lambda m: _days_ago(today, 7)),
        (r"this\s+month",                   lambda m: _months_ago(today, 1)),
        (r"recent(?:ly)?",                  lambda m: _days_ago(today, 30)),
        (r"latest",                         lambda m: {"start_date": str(today - timedelta(7)),
                                                        "end_date": str(today)}),
    ]

    lower = text.lower()
    for pattern, resolver in patterns:
        m = re.search(pattern, lower)
        if m:
            return resolver(m)

    # Fallback: try dateparser for anything else mentioning a date
    parsed = dateparser.parse(text, settings={"PREFER_DAY_OF_MONTH": "first", "RETURN_AS_TIMEZONE_AWARE": False})
    if parsed:
        d = parsed.date()
        return {"start_date": str(d), "end_date": str(today)}

    return None


def inject_dates_into_plan(plan: dict, time_range: dict[str, str] | None) -> dict:
    """Merge resolved time range into a query plan dict if not already present."""
    if not time_range:
        return plan
    filters = plan.get("filters", {})
    if "date_start" not in filters and "date_end" not in filters:
        filters["date_start"] = time_range["start_date"]
        filters["date_end"] = time_range["end_date"]
        plan["filters"] = filters
    return plan


def _days_ago(today: date, n: int) -> dict[str, str]:
    return {"start_date": str(today - timedelta(days=n)), "end_date": str(today)}


def _months_ago(today: date, n: int) -> dict[str, str]:
    # Approximate: 30 days per month
    return {"start_date": str(today - timedelta(days=30 * n)), "end_date": str(today)}
