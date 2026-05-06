"""In-memory reasoning trace buffer flushed to ``CallLog``."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TraceSink:
    """Collects tool calls and latency notes for dashboard / DB."""

    entries: list[dict[str, Any]] = field(default_factory=list)

    def log_tool(self, name: str, arguments: dict[str, Any], result: str) -> None:
        self.entries.append(
            {
                "type": "tool",
                "name": name,
                "arguments": arguments,
                "result": result[:4000],
            }
        )

    def log_event(self, kind: str, payload: dict[str, Any]) -> None:
        self.entries.append({"type": kind, **payload})
