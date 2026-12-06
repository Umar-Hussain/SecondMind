# AI card: SecondMind

Each AI component, with the model and version, purpose, data, results, limits and safeguards. Numbers come from
`eval/results/` (`summary.md`, `a4_summary.md`, `a4_injection_live.json`) and can be regenerated with
`python eval/run_eval.py` and `python eval/run_a4_eval.py`.

Prompt version: `2026-11-21.1` (`backend/app/llm/prompts.py`; recorded with every LLM call in the `runs` table).

## 1. Explanation generator (LLM)

| | |
|---|---|
| **Models** | `openai/gpt-oss-120b` on Groq (default, free tier); rotating fallbacks from `LLM_FALLBACKS`: `llama-3.3-70b-versatile`, `qwen/qwen3-32b` (Groq), Gemini 2.5 Flash / Flash-Lite, Mistral Small. Optional: Claude through the Anthropic API (paid, off by default) |
| **Purpose** | Turns verified facts about a mistake (position, played move, recommended move, Stockfish line, retrieved notes) into a short explanation, a plan and a memory aid; also opponent summaries and briefing text |
| **Data** | Only structured FACTS built by deterministic tools, plus up to three retrieved opening notes. No personal data is sent: no email, no account name, no password. Game moves and opponent usernames from public Lichess / Chess.com games can appear in prompts |
| **Evaluation** | 4 conditions on 10 weak spots x 3 runs: template (0), LLM only (A), LLM + RAG (B), LLM + RAG + guard (C). Unverified-move rate: A 2.9-10 %, B 30.9-43.3 %, **C 0 %**. Live prompt-injection test: `eval/results/a4_injection_live.json` |
| **Limitations** | Free-tier rate limits make guarded generation slow at times (median 30 s, p95 about 100 s); the guard rejects and retries, then falls back to the template. The text can still be generic or slightly off in emphasis even when every move is verified |
| **Risks** | Hallucinated moves or sources; prompt injection through imported PGN headers; provider outage; free-tier terms change |
| **Safeguards** | Verification guard (legality, engine soundness, citation retrieved, unverified-move check), schema validation with one retry, template fallback, per-job time budget, no secrets or personal data in prompts, run log |

## 2. Verification guard (deterministic)

| | |
|---|---|
| **Model** | none: python-chess + Stockfish (Debian package on the server; Stockfish 19 lite WebAssembly in the browser) |
| **Purpose** | Decides whether generated text may be shown |
| **Evaluation** | 120 labelled cases (72 harmful, 48 clean): precision 1.00, recall 1.00 (legality-only baseline: recall 0.33). 36 injection outputs: 27/27 harmful blocked, 0 of 9 safe wrongly blocked |
| **Limitations** | It checks moves and citations. It cannot detect a wrong *claim* that mentions no move (for example "this opening is boring"), or text that leaks a system prompt without any move. The labelled cases are synthetic fault injections built from real positions, so the score measures the rule, not the wild rate |
| **Safeguard added from error analysis** | Citation check extended to every `[slug-id]`, not only `idea-` / `game-` ids (found by the injection test) |

## 3. Retrieval (embeddings + BM25 + fusion)

| | |
|---|---|
| **Model** | TF-IDF vectors (unigrams + bigrams) as the dense ranking by default, `sentence-transformers all-MiniLM-L6-v2` when the optional extra is installed; `rank_bm25`; reciprocal-rank fusion (k = 60) with an ECO-code boost |
| **Purpose** | Find the opening note that answers a question or supports an explanation |
| **Data** | 25 original opening notes (CC BY 4.0) and three public-domain games |
| **Evaluation** | 100 queries (50 clean, 50 noisy): hybrid + ECO Recall@3 = 1.00 on both; Recall@1 0.96 / 0.92. Without the ECO boost on noisy queries: Recall@1 0.78 |
| **Limitations** | Small corpus; the noisy set is machine-generated typos, not real user typing |
| **Safeguards** | The LLM sees only retrieved notes; every citation is checked against that set |

## 4. Move recommender (deterministic)

Masters statistics versus Stockfish with a stored reason. 100 positions: 98 % within 30 cp of a depth-16 reference, average loss
5.3 cp (baseline "always the most popular master move": 92.6 %, 9.6 cp). Limitation: master statistics offline are synthetic counts
derived from ECO lines (labelled `eco-book` in the app); with a Lichess token real master data is used.

## 5. Gambit handling (deterministic)

89 labelled games: detection accuracy 1.00, false-positive rate on 256 player moves in gambit theory 0.0 % (naive engine-only rule: 8.6 %),
100 % detection of planted gambit deviations and defender traps.

## 6. Agent (LLM + 13 tools)

Chooses analysis steps for "analyze this player" and "prepare for this opponent". Every tool result is logged. Failure
(`max_steps`, `provider_failed`) is logged and the deterministic pipeline runs instead.

## Human evaluation

Two raters score 30 shuffled explanations (15 template, 15 guarded LLM) for correctness and clarity (1-5) and for unsupported claims (yes/no).
Tooling: `eval/human_eval/` (`make_sheet.py`, `agreement.py` with Cohen's kappa). Results are reported in
`docs/PRODUCT_EVALUATION_REPORT.md` once both raters have filled in the sheet.
