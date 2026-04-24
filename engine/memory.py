"""Structured conversation memory — stores last query's context for follow-up resolution."""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class QueryState:
    intent: str = ""
    metrics: list[str] = field(default_factory=list)
    filters: dict[str, Any] = field(default_factory=dict)
    group_by: list[str] = field(default_factory=list)
    tables: list[str] = field(default_factory=list)
    last_sql: str = ""
    last_answer: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    def context_snippet(self) -> str:
        """Short string injected into follow-up prompts so Claude can resolve references."""
        if not self.intent:
            return ""
        parts = [f"Previous query intent: {self.intent}"]
        if self.filters:
            parts.append(f"Filters in effect: {self.filters}")
        if self.metrics:
            parts.append(f"Metrics: {', '.join(self.metrics)}")
        if self.group_by:
            parts.append(f"Grouped by: {', '.join(self.group_by)}")
        return "\n".join(parts)


_state = QueryState()


def get_state() -> QueryState:
    return _state


def update_state(**kwargs: Any) -> None:
    for k, v in kwargs.items():
        if hasattr(_state, k):
            setattr(_state, k, v)


def reset_state() -> None:
    global _state
    _state = QueryState()
