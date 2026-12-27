"""Load official Twiggy Genie sample intents from data/twiggy_genie_v1/intents.json."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_INTENTS_PATH = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1" / "intents.json"


@dataclass(frozen=True)
class EvalIntent:
    id: int
    profile: dict[str, Any]
    text: str
    expect: dict[str, Any] = field(default_factory=dict)


def load_intents(path: Path = DEFAULT_INTENTS_PATH, limit: int | None = None) -> list[EvalIntent]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    intents = [
        EvalIntent(
            id=int(item["id"]),
            profile=dict(item.get("profile", {})),
            text=str(item.get("text", "")),
            expect=dict(item.get("expect", {})),
        )
        for item in raw
    ]
    if limit is not None:
        return intents[:limit]
    return intents
