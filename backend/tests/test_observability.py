from app.db import SessionLocal, init_db
from app.llm.client import llm_meta
from app.runlog import log_run
from app.services.observability import percentile, summarize


def test_llm_meta_has_model_and_prompt_version():
    meta = llm_meta()
    assert meta["prompt_version"] and meta["model"] and "provider" in meta


def test_percentile():
    assert percentile([], 0.5) == 0.0
    assert percentile([1, 2, 3, 4, 100], 0.5) == 3
    assert percentile(list(range(1, 101)), 0.95) == 95


def test_summary_groups_by_model_and_counts_fallbacks():
    init_db()
    meta = {"provider": "groq", "model": "m-test", "prompt_version": "pv-test"}
    log_run("llm", "obs_test", {"prompt": "x", **meta}, {}, True, 100.0, 10, 5)
    log_run("llm", "obs_test", {"prompt": "x", "attempt": 1, **meta}, {}, False, 300.0, 10, 5)
    log_run("agent", "provider_failed", {}, {}, False)
    with SessionLocal() as s:
        out = summarize(s, days=1)
    row = next(r for r in out["by_model"] if r["model"] == "m-test")
    assert row["calls"] == 2 and row["failures"] == 1 and row["prompt_version"] == "pv-test"
    assert row["cost_usd"] == 0.0  # free tier
    assert out["fallbacks"]["provider_failed_to_template"] >= 1
    assert out["fallbacks"]["llm_retries_after_rejection"] >= 1
