"""Agreement between the two human raters, and the comparison of the two systems.

    python eval/human_eval/agreement.py

Reads rating_sheet.csv (both raters filled in) and answer_key.csv. Reports for each criterion the percent
agreement, Cohen's kappa (unsupported-claim, yes/no) and quadratic-weighted kappa (1-5 scales), and the mean
rating of each system (average of the two raters). Fails clearly if the sheet is not filled in yet.
"""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent


def kappa(a: list, b: list, labels: list, weights: str = "none") -> float:
    k = len(labels)
    idx = {l: i for i, l in enumerate(labels)}
    n = len(a)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1 / n
    ra = [sum(r) for r in obs]
    cb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    def w(i, j):
        if weights == "quadratic":
            return ((i - j) ** 2) / ((k - 1) ** 2) if k > 1 else 0
        return 0 if i == j else 1
    do = sum(w(i, j) * obs[i][j] for i in range(k) for j in range(k))
    de = sum(w(i, j) * ra[i] * cb[j] for i in range(k) for j in range(k))
    return round(1 - do / de, 3) if de else 1.0


def main() -> None:
    rows = list(csv.DictReader((HERE / "rating_sheet.csv").open(encoding="utf-8")))
    key = {r["id"]: r["system"] for r in csv.DictReader((HERE / "answer_key.csv").open(encoding="utf-8"))}
    need = ["r1_correct_1to5", "r1_clear_1to5", "r1_unsupported_claim_yn",
            "r2_correct_1to5", "r2_clear_1to5", "r2_unsupported_claim_yn"]
    if any(not r[c].strip() for r in rows for c in need):
        raise SystemExit("rating_sheet.csv is not completely filled in by both raters yet.")
    out = {"n": len(rows), "criteria": {}, "by_system": {}}
    for crit in ("correct_1to5", "clear_1to5"):
        a = [int(r[f"r1_{crit}"]) for r in rows]
        b = [int(r[f"r2_{crit}"]) for r in rows]
        out["criteria"][crit] = {"percent_agreement": round(sum(x == y for x, y in zip(a, b)) / len(a), 3),
                                 "within_1_point": round(sum(abs(x - y) <= 1 for x, y in zip(a, b)) / len(a), 3),
                                 "weighted_kappa": kappa(a, b, [1, 2, 3, 4, 5], "quadratic")}
    a = [r["r1_unsupported_claim_yn"].strip().lower()[:1] for r in rows]
    b = [r["r2_unsupported_claim_yn"].strip().lower()[:1] for r in rows]
    out["criteria"]["unsupported_claim_yn"] = {"percent_agreement": round(sum(x == y for x, y in zip(a, b)) / len(a), 3),
                                                "kappa": kappa(a, b, ["n", "y"])}
    for system in sorted(set(key.values())):
        sub = [r for r in rows if key[r["id"]] == system]
        out["by_system"][system] = {
            "n": len(sub),
            "correct_mean": round(statistics.mean((int(r["r1_correct_1to5"]) + int(r["r2_correct_1to5"])) / 2 for r in sub), 2),
            "clear_mean": round(statistics.mean((int(r["r1_clear_1to5"]) + int(r["r2_clear_1to5"])) / 2 for r in sub), 2),
            "unsupported_claim_rate": round(statistics.mean(
                (r["r1_unsupported_claim_yn"].strip().lower().startswith("y") + r["r2_unsupported_claim_yn"].strip().lower().startswith("y")) / 2
                for r in sub), 3)}
    (HERE / "agreement.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
