# Group self-evaluation (Pure Product track), proposed scores with evidence

Group: Umar Hussain (23I-0701), Hamza Rizwan (23I-0564), Section B · Project: SecondMind · Deployed link: https://secondmind-17eh.onrender.com
Repository: https://github.com/Umar-Hussain/SecondMind

Scores are our honest estimate. Rows marked **(open)** depend on something the team still has to do before the demo; the note says what.

| Checkpoint | Max | Self | Evidence / note |
|---|---|---|---|
| B1 Core features complete | 8 | 7 | Accounts, trainer + library (47 courses), import, Game Check, Weak Spots, Scout, Drills, Progress all work in the deployed product (`docs/PRD.md`, demo video). Dropped from the A3 plan: concept clustering, chat tutor, image import (declared in the paper) |
| B2 End-to-end integration | 5 | 5 | React → FastAPI → Stockfish, Lichess/Chess.com, LLM chain, Postgres on Neon, all on the public site |
| B3 Feedback and scope changes | 3 | 3 | No instructor feedback was issued on Assignment 3, so there are no feedback points to address. Scope changes since the proposal are listed in the paper (section Limitations) and `docs/PRD.md` |
| B4 Robustness in use | 4 | 4 | 37/37 hostile inputs handled; provider chain with template fallback; guard; time budget; friendly Lichess/PGN errors |
| C1 Git repository | 2 | 2 | 219+ commits by both members; this submission's changes were made on a branch and merged by pull request; organised `backend/ frontend/ eval/ docs/ scripts/` |
| C2 Containerisation | 3 | 3 | `Dockerfile` (web build + API + Stockfish) and `docker-compose.yml` (app + Postgres), `docker compose up --build`. CI builds the image and validates the Compose file |
| C3 Configuration and secrets | 2 | 2 | `.env` git-ignored, `.env.example`, secrets only in Render settings; scan of all commits found none |
| C4 CI/CD and testing | 3 | 3 | GitHub Actions: pytest, evaluation smoke test, front-end build, Docker build on every push and PR; Render auto-deploys main |
| C5 Public deployment | 2 | 2 | Render + Neon; `/health`; 0 failures in 160 measured requests. Free host sleeps when idle: open the link a minute before the demo |
| C6 AI observability and versioning | 2 | 2 | `runs` table with provider, model, prompt version, latency, tokens, errors; `/api/admin/observability`. (Own implementation rather than Langfuse/LangSmith, which the brief lists as examples) |
| D1 Evaluation datasets | 3 | 3 | Guard 120, recommender 100, retrieval 100 (50 + 50 noisy), gambit 89 (justified), importer 37, injection 36 + 24 live |
| D2 Metrics | 3 | 3 | Recall@k, MRR, precision/recall/F1, loss in centipawns, unverified-move and citation validity, latency |
| D3 Comparison of alternatives | 4 | 4 | Retrieval (6 variants), guard vs legality-only, recommender vs most-popular, gambit rules vs engine-only, 4 LLM conditions |
| D4 Error analysis | 2 | 2 | Categorised failures with examples and fixes; the injection test found a real guard gap which was fixed and regression-tested |
| D5 Robustness and safety | 3 | 3 | Noisy/out-of-scope inputs, prompt injection offline and live, hallucination measured per condition |
| D6 Human evaluation | 3 | 0 **(open)** | Rating sheet and kappa script are ready (`eval/human_eval/`). **Both members must rate the 30 items, then run `agreement.py` and rebuild the report and paper.** Then 3 |
| D7 Performance and cost | 2 | 2 | Median/p95 for deployed endpoints and for guarded generation, tokens, cost at reference price, fallback rate |
| E1 System description | 4 | 4 | Demonstration paper sections 1-3 |
| E2 AI components and evaluation summary | 4 | 4 | Paper sections 3-4 |
| E3 Demonstration scenario and writing | 4 | 4 | Paper (IEEE template, 4-6 pages, references); scenario and limitations included |
| E4 Product evaluation report | 8 | 6 **(open)** | `docs/PRODUCT_EVALUATION_REPORT.md` (functional pass rate, AI evaluation, performance and cost, safety); rises to 8 once human evaluation is in |
| E5 Product documents | 5 | 5 | `docs/PRD.md` (acceptance criteria), `docs/openapi.json` (+ live `/docs`), `docs/USER_GUIDE.md` with deployment runbook |
| F1 README | 1 | 1 | Purpose, Docker, tests, deployment link, status |
| F2 Architecture document | 2 | 2 | Diagram, components, data model, AI vs deterministic |
| F3 AI card | 2 | 2 | Per component: model, version, purpose, data, results, limits, risks, safeguards |
| F4 Investor pitch | 5 | 4 **(open)** | 10 slides + Lean Canvas appendix. **Compare the canvas with your Assignment 3 canvas and edit if they differ** |
| G1 Demonstration delivery | 3 | - | At the demo: both members present, include the two failure cases (bad import, injected instruction) |

**Deductions we checked against:** not a thin API wrapper (tools, retrieval, guard, SM-2, gambit rules); no LLM used for arithmetic or rule checks; results reproducible by scripts; no exposed secrets; AI tool declaration included (`docs/AI_TOOL_DECLARATION.md`).

Self-declared contribution (agreed by the two members): **Umar about 60 %, Hamza about 40 %.** The work was shared and iterative: Hamza proposed the base website design and built parts of the features and improvements (for example the engine-evaluation consistency checks), and Umar then improved and extended them, and the reverse. Because all development used Claude Code on Umar's laptop, including the sessions where Hamza worked, the commit history under-represents Hamza (Umar 168+ commits, Hamza 50 at the time of writing) and is not a measure of contribution.
