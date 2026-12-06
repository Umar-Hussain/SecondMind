# Viva guide (for the two team members, not part of the grading package)

Every member is questioned individually on the architecture, the AI components, the evaluation, the written work and their own code. Read this the evening before; each answer is meant to be said in 30 seconds.

## The 60-second story
Club players prepare openings alone. SecondMind reads their Lichess / Chess.com games, compares them with their repertoire, ranks the costly habits, explains each fix and drills it. A language model writes the explanation, but code produces every chess fact and a guard blocks any text with an illegal or unverified move or an unretrieved source.

## Architecture (be able to draw it)
React app, FastAPI, background jobs, deterministic tools (python-chess, Stockfish, ECO, gambit rules, SM-2), hybrid retrieval, LLM chain, guard, Postgres/SQLite, `runs` table for observability. One Docker image; Compose adds Postgres; Render + Neon in production.

## Likely questions
| Question | Short answer |
|---|---|
| Which parts are AI? | Retrieval ranking, explanation text, opponent summary, the tool-choosing agent. Everything chess-factual is code |
| Why not fine-tune? | Facts change per position and cannot be baked in; the guard gives reliability; no GPU budget |
| What does the guard check? | Move legality, that every move in the text is one the tools verified (engine/masters), and that every `[slug]` citation was retrieved |
| How did you evaluate the guard? | 120 labelled cases built from real positions (72 faulty), recall 1.00 vs 0.33 for a legality-only check. Honest limit: synthetic faults, so it measures the rule, not the wild rate |
| Does retrieval help? | Without the guard it made hallucination worse (unverified moves 31-43% vs 3-10%), because the model copies moves from notes. With the guard: 0% |
| What did error analysis find? | The injection test showed citations with an unknown prefix passed; fixed by treating any bracketed slug as a citation, with a regression test |
| Prompt injection? | PGN headers can reach the prompt. Offline: 27/27 harmful outputs blocked. Live: the model did not follow the injection in 24 pairs; unguarded outputs still had unverified moves in 10 of 24, guarded 0 |
| Latency and cost? | Pages ~230 ms median on the public site; guarded report: tens of seconds on free tier, so it runs as a background job; cost $0 on free tiers, about $0.003 per report at a small paid model's price |
| Why SM-2 in code, not an LLM? | Dates and arithmetic belong in code (also a rubric deduction) |
| What if the LLM is down? | Provider chain with free fallbacks, then template text; logged in `runs` |
| How do you keep secrets out? | `.env` git-ignored, Render settings, scanned all 219 commits by value |
| What did you drop from A3? | Concept clustering, chat tutor, image import, to spend time on evaluation, robustness and the Opening Trainer |
| What are the limits? | Guard checks moves and sources, not every claim; small corpus; synthetic fixtures; free-tier rate limits; human evaluation by two authors |

## Know your own code
Umar: backend (`routes.py`, `analysis_jobs.py`, `pgn_input.py`, `library_seed.py`, `verify.py`), evaluation (`eval/`), launcher, deployment.
Hamza: front-end polish and accessibility, health diagnostics, race-condition fix in job polling (see `git log --author`). **Each member: open three of your own commits and explain them.**

## Demo checklist (live)
1. Open the public link a minute early (free host sleeps). 2. Sign in, Opening Trainer: play a line. 3. Game Check, Weak Spots: try the habit, then the better move. 4. **Failure case 1:** paste non-chess text into Import. 5. **Failure case 2:** show the evaluation card / `a4_injection_outputs.csv` and the guard test. 6. Show `.github/workflows`, a green run, `docker-compose.yml`, `/api/admin/observability`. 7. Re-run one metric: `python eval/run_a4_eval.py --quick`.
