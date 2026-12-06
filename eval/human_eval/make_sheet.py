"""Build the human-evaluation rating sheet.

    python eval/human_eval/make_sheet.py          # needs LLM_API_KEY for the AI-written half

30 explanations of opening mistakes, shuffled and unlabelled: 15 written by the deterministic template and
15 written by the LLM behind the verification guard (same 15 positions). Two raters fill in
`rating_sheet.csv` on their own, without seeing each other's columns, then run `agreement.py`.
`answer_key.csv` says which system wrote each row; raters must not open it until they are done.
"""

from __future__ import annotations

import csv
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ.setdefault("OFFLINE", "1")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

import run_eval as ev  # noqa: E402

from app.llm import client  # noqa: E402
from app.services import report  # noqa: E402

N = 15


def main() -> None:
    leaks = [lk for lk in ev.mine_leaks(ev.fixture_games(), depth=ev.DEPTH) if lk.kind != "gambit_note"]
    leaks = (leaks * 3)[:N]
    rows = []
    for i, lk in enumerate(leaks):
        f = report.gather_facts(lk, depth=ev.DEPTH, use_rag=True)
        for system, mode in (("template", "template"), ("llm_guarded", "full")):
            out, by = report.explain(f, mode=mode)
            for _ in range(5 if mode == "full" else 0):  # free-tier rate limits: pause and retry
                if by == "llm":
                    break
                time.sleep(25)
                out, by = report.explain(f, mode=mode)
            if mode == "full" and by != "llm":
                system = "template(fallback)"
            text = " ".join(x for x in (out.explanation, out.plan, out.memory_aid) if x)
            rows.append({"system": system, "position_fen": lk.fen, "opening": lk.opening_name,
                         "played": f.played_san, "better": f.rec_san, "text": text})
    random.Random(5).shuffle(rows)
    key, sheet = [], []
    for i, r in enumerate(rows, 1):
        key.append({"id": i, "system": r["system"]})
        sheet.append({"id": i, "opening": r["opening"], "position_fen": r["position_fen"], "player_played": r["played"],
                      "better_move": r["better"], "explanation": r["text"],
                      "r1_correct_1to5": "", "r1_clear_1to5": "", "r1_unsupported_claim_yn": "",
                      "r2_correct_1to5": "", "r2_clear_1to5": "", "r2_unsupported_claim_yn": ""})
    for name, data in (("rating_sheet.csv", sheet), ("answer_key.csv", key)):
        with (HERE / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)
    print(f"wrote {len(sheet)} rows; LLM available: {client.is_available()}")
    ev.engine.shutdown()


if __name__ == "__main__":
    main()
