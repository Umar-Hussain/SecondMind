# SecondMind: architecture

**Deployed at** https://secondmind-17eh.onrender.com · **Repository** https://github.com/Umar-Hussain/SecondMind

## 1. System diagram

```mermaid
flowchart LR
  subgraph Browser
    UI[React 18 + Vite web app<br/>Opening Trainer, Game Check, Weak Spots, Scout, Drills, Progress]
    WASM[Stockfish WebAssembly<br/>live analysis]
  end
  subgraph Server["FastAPI service (one Docker container)"]
    API[REST API /api<br/>auth, repertoires, library, analysis, quiz]
    JOBS[Background analysis jobs<br/>APScheduler + thread pool]
    TOOLS[Deterministic tools<br/>python-chess, Stockfish, ECO, gambits, SM-2, RAG retrieval, verification guard]
    LLM[LLM layer<br/>ChainBackend, prompts, schema validation, time budget]
    OBS[Observability<br/>runs table, /admin/observability]
  end
  DB[(PostgreSQL on Neon<br/>SQLite locally)]
  LI[Lichess API]
  CC[Chess.com API]
  GROQ[Free LLM providers<br/>Groq, Gemini, Mistral, OpenRouter, Cerebras]
  UI -->|HTTPS JSON| API
  UI --- WASM
  API --> TOOLS
  API --> JOBS
  JOBS --> TOOLS
  JOBS --> LLM
  LLM -->|only after TOOLS verify the facts| GROQ
  TOOLS --> LI
  TOOLS --> CC
  API --> DB
  JOBS --> DB
  LLM --> OBS
  TOOLS --> OBS
  OBS --> DB
```

Deployment: GitHub (main) → GitHub Actions CI (tests, build, Docker image) → Render builds the same `Dockerfile` and
serves it at the public link; the database is Neon Postgres. Locally, `docker compose up --build` starts the app
plus a Postgres container with one command; the Windows shortcut runs the same app on SQLite.

## 2. Components and responsibilities

| Component | Where | Responsibility |
|---|---|---|
| Web app | `frontend/src` | Pages, board with click/drag moves (react-chessboard + chess.js), plain-language intros, live Stockfish (WASM) |
| API | `backend/app/api/routes.py` | Accounts, repertoires and library, analysis jobs, quizzes, progress, admin; 46 documented paths (`docs/openapi.json`) |
| Ingestion | `tools/lichess.py`, `tools/chesscom.py`, `tools/games.py`, `tools/pgn_input.py` | Fetch games, normalise, de-duplicate across platforms, harden PGN / study input with friendly errors |
| Repertoire engine | `tools/repertoire.py`, `tools/deviations.py` | Position-keyed tree (handles transpositions), lines, deviations ranked by number of games, uncovered opponent replies |
| Leak mining | `tools/leaks.py`, `tools/gambits.py` | Stockfish-judged recurring mistakes; gambit-aware rules so intended sacrifices are not flagged |
| Recommender | `tools/recommend.py`, `tools/masters.py` | Chooses the move to play instead: master statistics versus engine, with a stored reason |
| Retrieval (RAG) | `tools/rag.py` | Hybrid dense + BM25 with reciprocal-rank fusion over 25 opening notes and master games, with citations |
| Verification guard | `tools/verify.py` | Rejects any generated text with an illegal move, an engine-unverified move or a citation that was not retrieved |
| LLM layer | `llm/client.py`, `llm/prompts.py`, `llm/agent.py` | Provider chain with fallbacks, structured JSON with retries, versioned prompts, 13-tool agent |
| Report service | `services/report.py`, `services/analysis_jobs.py` | Facts → prompt → guarded explanation → saved report; falls back to a template |
| Drills | `tools/quiz.py`, `tools/srs.py` | Puzzles from the player's own mistakes, SM-2 spaced repetition |
| Opening library | `tools/library_seed.py`, `backend/data/courses` | 47 ready-made courses (27 ECO, 20 Lichess open database), per-user line progress |
| Observability | `runlog.py`, `services/observability.py` | Every LLM and tool call, with model, prompt version, latency, tokens, errors; summary at `/api/admin/observability` |

## 3. Data model (SQLAlchemy, `backend/app/models.py`)

| Table | Holds |
|---|---|
| `users` | username, hashed password (salted), role (user / admin), rating, display name |
| `games` | normalised games per user (source, colour, result, UCI moves, PGN); unique per user and source id |
| `repertoires`, `repertoire_nodes` | a course: colour, tags, description, library flag, `copied_from_id`; its position-keyed move tree |
| `line_progress` | per user and line: learned flag, practice counts |
| `repertoire_deviations`, `uncovered_lines` | where games left the repertoire; opponent replies the repertoire does not cover |
| `leaks` | recurring mistakes: position, played move, average loss, frequency, status (open / improving / plugged) |
| `saved_reports` | the weak-spot report built in the background (JSON) |
| `gambits`, `theory_docs` | gambit definitions and the retrieval corpus |
| `opponent_profiles`, `briefings`, `prep_lines` | scouting results and preparation lines |
| `move_recommendations` | chosen move, source (master / engine), reason, verified flag |
| `quizzes`, `reviews` | drills and every answer; SM-2 state |
| `runs` | audit log: kind, name, input (with model and prompt version), output, ok, latency, tokens |
| `engine_cache` | cached Stockfish evaluations |

## 4. What uses AI and what is deterministic code

| Capability | AI or code | Why |
|---|---|---|
| Opening classification, move legality, evaluation, game fetching, repertoire tree and deviations | **Code** (python-chess, Stockfish, ECO tables) | Facts must be exact; an LLM must not do rule checks |
| Which move to recommend | **Code**: masters versus engine rule | Verifiable against Stockfish |
| Gambit detection and gambit-aware leak rules | **Code** | Zero false positives on gambit theory is measurable |
| Spaced repetition (SM-2), drill selection | **Code** | Arithmetic and dates belong in code |
| Retrieval of opening ideas | **AI-adjacent**: embeddings + BM25 (no generation) | Evaluated with Recall@k and MRR |
| Explanation text of a weak spot, plan, memory aid | **LLM**, behind the guard | The one place language is the product |
| Opponent summary, briefing text | **LLM**, behind the guard, with a template fallback | Same |
| Agent that chooses tools (analysis workflows) | **LLM** with 13 deterministic tools | Tool choice, not chess facts, comes from the model |
| Check that generated text is safe to show | **Code** (verification guard) | The model is never its own judge |

The central rule: deterministic tools produce every chess fact; the LLM explains; nothing the model says about a move,
an evaluation or a source reaches the user unless the guard has verified it.

## 5. Configuration and secrets

All configuration is environment-based (`backend/app/config.py`, `.env.example`). Keys (`LLM_API_KEY`, `LLM_FALLBACKS`,
`LICHESS_TOKEN`, `SECRET_KEY`, `DATABASE_URL`, admin password) live only in the git-ignored `.env` or in the host's
secret settings. The Docker image contains no secrets.
