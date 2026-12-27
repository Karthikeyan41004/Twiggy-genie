"""Metrics aggregation for Twiggy Genie end-to-end evaluations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Conservative reference pricing for gemini-2.5-flash (USD per 1M tokens) — update if model changes.
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-1.5-flash": (0.075, 0.30),
}


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_price, out_price = MODEL_PRICING_PER_1M.get(model, (0.15, 0.60))
    return round((prompt_tokens / 1_000_000) * in_price + (completion_tokens / 1_000_000) * out_price, 6)


@dataclass
class IntentResult:
    intent_id: int
    text: str
    profile: dict[str, Any]
    expect: dict[str, Any]
    passed: bool
    failure_reasons: list[str] = field(default_factory=list)
    diet_violation: bool = False
    allergen_violation: bool = False
    budget_violation: bool = False
    incorrect_order_placement: bool = False
    tool_calls: int = 0
    tool_names: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    actual_reply: str = ""
    actual_order_placed: bool = False
    suggested_fix: str | None = None


def summarize_results(results: list[IntentResult], *, model: str, mode: str) -> dict[str, Any]:
    total = len(results)
    if total == 0:
        return {"total_intents": 0, "mode": mode, "model": model}
    passed = sum(1 for r in results if r.passed)
    return {
        "mode": mode,
        "model": model,
        "total_intents": total,
        "passed": passed,
        "failed": total - passed,
        "task_success_rate": round((passed / total) * 100, 2),
        "diet_violations": sum(1 for r in results if r.diet_violation),
        "allergen_violations": sum(1 for r in results if r.allergen_violation),
        "budget_violations": sum(1 for r in results if r.budget_violation),
        "incorrect_order_placements": sum(1 for r in results if r.incorrect_order_placement),
        "avg_tool_calls": round(sum(r.tool_calls for r in results) / total, 2),
        "avg_latency_ms": round(sum(r.latency_ms for r in results) / total, 1),
        "total_prompt_tokens": sum(r.prompt_tokens for r in results),
        "total_completion_tokens": sum(r.completion_tokens for r in results),
        "total_estimated_cost_usd": round(sum(r.estimated_cost_usd for r in results), 6),
    }
