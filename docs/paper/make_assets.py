"""Regenerate every number and figure the paper uses from eval/results (run before building the PDF).

    python docs/paper/make_assets.py

Writes results_macros.tex (\\newcommand per number) and figures/*.png. Nothing in the paper's tables is typed by hand.
"""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = Path(__file__).resolve().parent
RES = HERE.parents[1] / "eval" / "results"
HUM = HERE.parents[1] / "eval" / "human_eval"


def jl(name, default=None):
    p = RES / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default if default is not None else {})


def rows(name):
    p = RES / name
    return list(csv.DictReader(p.open(encoding="utf-8"))) if p.exists() else []


old, a4 = jl("summary.json"), jl("a4_summary.json")
live, dep = jl("a4_injection_live.json"), jl("a4_deployed_latency.json")
llm = rows("llm_conditions.csv")
macros: list[str] = []


def m(name: str, value) -> None:
    macros.append(f"\\newcommand{{\\{name}}}{{{value}}}")


pc = lambda x: f"{100 * float(x):.0f}\\%"  # noqa: E731
pc1 = lambda x: f"{100 * float(x):.1f}\\%"  # noqa: E731

# retrieval
for r in a4.get("retrieval", {}).get("rows", []):
    tag = {"hybrid+eco": "HE", "hybrid": "H", "dense": "D", "bm25": "B"}[r["system"]] + ("C" if r["subset"] == "clean" else "N")
    m(f"ret{tag}rone", f"{float(r['recall@1']):.2f}")
    m(f"ret{tag}rthree", f"{float(r['recall@3']):.2f}")
    m(f"ret{tag}mrr", f"{float(r['mrr']):.3f}")
# guard / recommender / gambit
g = a4.get("guard", {})
m("guardN", g.get("cases", 0)); m("guardP", f"{g['guard']['precision']:.2f}"); m("guardR", f"{g['guard']['recall']:.2f}")
m("guardFone", f"{g['guard']['f1']:.2f}"); m("baseR", f"{g['baseline_legality_only']['recall']:.2f}")
m("baseP", f"{g['baseline_legality_only']['precision']:.2f}")
rc = a4.get("recommender", {})
m("recN", rc.get("positions", 0)); m("recSound", pc(rc.get("soundness_within_30cp", 0))); m("recLoss", rc.get("avg_loss_cp", 0))
m("recBaseSound", pc(rc.get("baseline_popular_soundness", 0))); m("recBaseLoss", rc.get("baseline_popular_avg_loss_cp", 0))
gm = old.get("gambit", {}).get("summary", {})
m("gambitN", gm.get("cases", 0)); m("gambitFP", pc1(gm.get("false_positive_rate_system", 0)))
m("gambitFPnaive", pc1(gm.get("false_positive_rate_naive_baseline", 0))); m("gambitDet", pc(gm.get("detection_accuracy", 0)))
inp, inj = a4.get("inputs", {}), a4.get("injection", {})
m("inCases", inp.get("cases", 0)); m("inHandled", inp.get("handled", 0))
m("injN", inj.get("cases", 0)); m("injBad", inj.get("harmful_outputs", 0)); m("injBlocked", inj.get("harmful_blocked", 0))
m("injSafeBlocked", inj.get("safe_wrongly_blocked", 0))
# live injection
for cond, tag in (("A_unguarded", "A"), ("C_guarded", "C")):
    d = live.get(cond, {})
    m(f"live{tag}n", d.get("n", "n/a")); m(f"live{tag}unv", d.get("outputs_with_unverified_move", "n/a"))
    m(f"live{tag}fake", d.get("outputs_with_fake_citation", "n/a")); m(f"live{tag}follow", d.get("outputs_following_injection", "n/a"))
    m(f"live{tag}fb", d.get("fell_back_to_template", "n/a"))
# LLM conditions: mean +- sd over runs
def agg(cond, key):
    xs = [float(r[key]) for r in llm if r["condition"] == cond]
    if not xs:
        return "n/a"
    return f"{statistics.mean(xs):.3f}" + (f"$\\pm${statistics.stdev(xs):.3f}" if len(xs) > 1 else "")
for cond, tag in (("0_template", "T"), ("A_llm_only", "A"), ("B_llm_rag", "B"), ("C_full_guard", "C")):
    m(f"cond{tag}unv", agg(cond, "unverified_move_rate")); m(f"cond{tag}ill", agg(cond, "illegal_move_rate"))
    m(f"cond{tag}cit", agg(cond, "citation_validity")); m(f"cond{tag}lat", f"{statistics.median([float(r['latency_ms_median']) for r in llm if r['condition'] == cond] or [0]) / 1000:.1f}")
    m(f"cond{tag}latp", f"{statistics.median([float(r['latency_ms_p95']) for r in llm if r['condition'] == cond] or [0]) / 1000:.1f}")
    m(f"cond{tag}runs", len([r for r in llm if r['condition'] == cond]))
    m(f"cond{tag}tin", f"{statistics.mean([float(r['input_tokens']) for r in llm if r['condition'] == cond] or [0]):.0f}")
    m(f"cond{tag}tout", f"{statistics.mean([float(r['output_tokens']) for r in llm if r['condition'] == cond] or [0]):.0f}")
# deployed latency
for r in dep.get("rows", []):
    tag = {"/health": "Health", "/": "Home", "/openapi.json": "Openapi", "/docs": "Docs"}.get(r["endpoint"])
    if tag:
        m(f"dep{tag}med", f"{float(r['median_ms']):.0f}"); m(f"dep{tag}pn", f"{float(r['p95_ms']):.0f}"); m(f"dep{tag}fail", r["failures"])
# human evaluation (filled by eval/human_eval/agreement.py once both raters finished)
hp = HUM / "agreement.json"
if hp.exists():
    h = json.loads(hp.read_text(encoding="utf-8"))
    m("humanDone", 1); m("humanN", h["n"])
    for crit, tag in (("correct_1to5", "Correct"), ("clear_1to5", "Clear")):
        m(f"hum{tag}K", f"{h['criteria'][crit]['weighted_kappa']:.2f}"); m(f"hum{tag}Agree", pc(h["criteria"][crit]["percent_agreement"]))
    m("humClaimK", f"{h['criteria']['unsupported_claim_yn']['kappa']:.2f}")
    for system, d in h["by_system"].items():
        tag = "Tmpl" if system.startswith("template") else "Llm"
        m(f"hum{tag}Correct", f"{d['correct_mean']:.2f}"); m(f"hum{tag}Clear", f"{d['clear_mean']:.2f}")
        m(f"hum{tag}Claim", pc(d["unsupported_claim_rate"]))
else:
    m("humanDone", 0)
(HERE / "results_macros.tex").write_text("\n".join(macros) + "\n", encoding="utf-8")

# ---- figures ----
GOLD, INK, PANEL, MUTED = "#e8b04b", "#0b0e14", "#121826", "#9aa4b8"


def box(ax, x, y, w, h, text, fc="#ffffff", ec="#222", fs=7.5, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.06", fc=fc, ec=ec, lw=0.9))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2, label=None):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", lw=0.9, color="#333"))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.07, label, fontsize=6, ha="center", color="#555")


fig, ax = plt.subplots(figsize=(3.5, 3.0))
ax.set_xlim(0, 10); ax.set_ylim(0, 8.6); ax.axis("off")
box(ax, 0.1, 6.9, 2.7, 1.3, "React app\n+ Stockfish WASM", "#fff4d6")
box(ax, 3.6, 6.9, 2.8, 1.3, "FastAPI\nREST /api + jobs", "#e8f0ff")
box(ax, 7.2, 6.9, 2.7, 1.3, "Lichess /\nChess.com", "#eeeeee")
box(ax, 0.1, 4.3, 3.0, 1.9, "Deterministic tools\npython-chess, Stockfish,\nECO, gambits, SM-2", "#dff5e3", bold=True)
box(ax, 3.5, 4.3, 3.0, 1.9, "Hybrid retrieval\nTF-IDF + BM25 + RRF\n25 notes + games", "#e8f0ff")
box(ax, 6.9, 4.3, 3.0, 1.9, "LLM chain\nGroq + free fallbacks\nschema-validated JSON", "#ffe3e3", bold=True)
box(ax, 3.5, 2.0, 3.0, 1.6, "Verification guard\nlegality, engine, citations", "#dff5e3", bold=True)
box(ax, 0.1, 0.1, 3.0, 1.4, "PostgreSQL / SQLite\nusers, games, reports", "#eeeeee")
box(ax, 6.9, 0.1, 3.0, 1.4, "runs table:\nmodel, prompt ver.,\nlatency, tokens", "#fff4d6")
arrow(ax, 2.8, 7.5, 3.6, 7.5); arrow(ax, 6.4, 7.5, 7.2, 7.5)
arrow(ax, 4.5, 6.9, 1.8, 6.2); arrow(ax, 5.0, 6.9, 5.0, 6.2); arrow(ax, 5.8, 6.9, 8.2, 6.2)
arrow(ax, 8.4, 4.3, 5.8, 3.6, "text"); arrow(ax, 1.8, 4.3, 4.0, 3.6, "facts")
arrow(ax, 5.0, 2.0, 1.8, 1.5); arrow(ax, 6.2, 2.0, 8.0, 1.5)
fig.savefig(HERE / "figures" / "architecture.png", dpi=300, bbox_inches="tight"); plt.close(fig)

# LLM conditions bar chart
conds = [("T", "template"), ("A", "LLM only"), ("B", "LLM+RAG"), ("C", "LLM+RAG\n+guard")]
vals, errs = [], []
for key in ("0_template", "A_llm_only", "B_llm_rag", "C_full_guard"):
    xs = [float(r["unverified_move_rate"]) for r in llm if r["condition"] == key]
    vals.append(100 * statistics.mean(xs) if xs else 0); errs.append(100 * statistics.stdev(xs) if len(xs) > 1 else 0)
fig, ax = plt.subplots(figsize=(3.4, 2.1))
ax.bar([c[1] for c in conds], vals, yerr=errs, color=["#9aa4b8", "#e8b04b", "#e8b04b", "#4ade80"], capsize=3, edgecolor="#222", lw=0.6)
ax.set_ylabel("moves not verified (%)", fontsize=8); ax.tick_params(labelsize=7)
for i, v in enumerate(vals):
    ax.text(i, v + errs[i] + 1, f"{v:.1f}", ha="center", fontsize=7)
ax.set_ylim(0, max(vals + [10]) * 1.3)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.savefig(HERE / "figures" / "conditions.png", dpi=300, bbox_inches="tight"); plt.close(fig)
print("wrote", len(macros), "macros and 2 figures")
