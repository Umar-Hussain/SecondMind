"""AI observability: a summary of the ``runs`` audit log.

Every LLM call, tool call, verification and job is written to the ``runs`` table (see ``runlog``),
with the provider, model and prompt version for LLM calls. This module turns that log into the numbers
an operator needs: latency (median and 95th percentile), tokens, estimated cost, failure rate and how
often the system had to fall back (provider failed, rejected output retried).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Run

# USD per token (input, output). Groq's free tier and local Ollama cost nothing; the paid models are
# list prices, so "what would this cost on a paid plan" can be shown next to the real (zero) cost.
PRICES = {
    "groq": (0.0, 0.0), "ollama": (0.0, 0.0), "openai_compat": (0.0, 0.0),
    "anthropic": (4.0 / 1e6, 20.0 / 1e6),
}
# Reference price used for "cost if this ran on a paid model" (USD per token).
PAID_REFERENCE = (0.15 / 1e6, 0.60 / 1e6)


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    return round(xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))], 1)


def _cost(provider: str, tin: int, tout: int, reference: bool = False) -> float:
    pi, po = PAID_REFERENCE if reference else PRICES.get((provider or "").lower(), (0.0, 0.0))
    return tin * pi + tout * po


def summarize(session: Session, days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = session.scalars(select(Run).where(Run.created_at >= since)).all()
    groups: dict[tuple[str, str], list[Run]] = defaultdict(list)
    for r in rows:
        groups[(r.kind, r.name)].append(r)

    def stats(items: list[Run]) -> dict:
        lat = [r.latency_ms for r in items]
        return {"calls": len(items), "failures": sum(not r.ok for r in items),
                "failure_rate": round(sum(not r.ok for r in items) / len(items), 3) if items else 0.0,
                "latency_ms_median": percentile(lat, 0.5), "latency_ms_p95": percentile(lat, 0.95),
                "input_tokens": sum(r.input_tokens for r in items), "output_tokens": sum(r.output_tokens for r in items)}

    by_name = [{"kind": k, "name": n, **stats(v)} for (k, n), v in sorted(groups.items())]
    llm = [r for r in rows if r.kind == "llm"]
    models: dict[tuple[str, str, str], list[Run]] = defaultdict(list)
    for r in llm:
        m = r.input_json or {}
        models[(m.get("provider", "?"), m.get("model", "?"), m.get("prompt_version", "?"))].append(r)
    by_model = []
    for (prov, model, pv), items in sorted(models.items()):
        tin, tout = sum(r.input_tokens for r in items), sum(r.output_tokens for r in items)
        by_model.append({"provider": prov, "model": model, "prompt_version": pv, **stats(items),
                         "cost_usd": round(_cost(prov, tin, tout), 4),
                         "cost_usd_on_paid_reference": round(_cost(prov, tin, tout, reference=True), 4),
                         "cost_usd_per_call": round(_cost(prov, tin, tout) / len(items), 6) if items else 0.0})
    fallbacks = sum(1 for r in rows if r.kind == "agent" and r.name == "provider_failed")
    retried = sum(1 for r in llm if (r.input_json or {}).get("attempt", 0) > 0)
    return {"window_days": days, "total_runs": len(rows), "llm_calls": len(llm), "overall": stats(rows),
            "llm": stats(llm), "by_name": by_name, "by_model": by_model,
            "fallbacks": {"provider_failed_to_template": fallbacks, "llm_retries_after_rejection": retried,
                          "fallback_rate": round((fallbacks + retried) / len(llm), 3) if llm else 0.0}}
