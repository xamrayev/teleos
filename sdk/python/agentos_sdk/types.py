from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Event:
    id: int | None
    type: str
    data: dict[str, Any]


def parse_sse(lines):
    """SSE satrlaridan Event'lar yasaydi (generator)."""
    ev_id, ev_type, data = None, "message", []
    for raw in lines:
        line = raw.rstrip("\r")
        if not line:
            if data:
                import json

                yield Event(int(ev_id) if ev_id else None, ev_type, json.loads("\n".join(data)))
            ev_id, ev_type, data = None, "message", []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "id":
            ev_id = value
        elif field == "event":
            ev_type = value
        elif field == "data":
            data.append(value)
