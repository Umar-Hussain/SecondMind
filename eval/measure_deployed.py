"""Latency of the deployed product (public endpoints only, no account needed).

    python eval/measure_deployed.py [base_url] [n]      # default: the Render site, n=40 per endpoint

Writes eval/results/a4_deployed_latency.csv / .json. Contains no personal data: it only reads public pages.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
import time
from pathlib import Path

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://secondmind-17eh.onrender.com").rstrip("/")
N = int(sys.argv[2]) if len(sys.argv) > 2 else 40
ENDPOINTS = ["/health", "/", "/openapi.json", "/docs"]
OUT = Path(__file__).resolve().parent / "results"


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))], 1)


def main() -> None:
    rows, summary = [], {}
    with httpx.Client(timeout=60, follow_redirects=True) as c:
        c.get(BASE + "/health")  # wake a sleeping free instance; not counted
        for ep in ENDPOINTS:
            lat, fail = [], 0
            for _ in range(N):
                t = time.perf_counter()
                try:
                    ok = c.get(BASE + ep).status_code < 400
                except httpx.HTTPError:
                    ok = False
                lat.append((time.perf_counter() - t) * 1000)
                fail += not ok
                time.sleep(0.2)
            row = {"endpoint": ep, "n": N, "failures": fail, "median_ms": pct(lat, 0.5), "p95_ms": pct(lat, 0.95),
                   "mean_ms": round(statistics.mean(lat), 1)}
            rows.append(row)
            print(row, flush=True)
    OUT.mkdir(exist_ok=True)
    with (OUT / "a4_deployed_latency.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    summary = {"base": BASE, "rows": rows, "measured_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    (OUT / "a4_deployed_latency.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
