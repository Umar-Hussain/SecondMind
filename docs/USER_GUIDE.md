# SecondMind: user guide and deployment runbook

## Part 1. User guide

**Open the app:** https://secondmind-17eh.onrender.com (the free host sleeps when idle; the first load can take about 30 seconds).
On a Windows laptop, double-click the **SecondMind** desktop shortcut instead: everything runs on your own computer and is fast.

1. **Create an account.** Sign up with a username and password (6+ characters). Your data is private to you.
2. **Opening Trainer.** Pick a course (47 ready-made, or import your own with **+ Import**). Use **Learn** to see the moves with arrows,
   then **Practice** to play the lines from memory. Click a piece and then a square, or drag it.
3. **Game Check.** Enter your Lichess or Chess.com username, press **Fetch my games**. A progress bar shows the background job.
   The page then lists where your games left your repertoire, most frequent first, with the move you played, your repertoire's move
   and the move to play instead.
4. **Weak Spots.** The costly opening habits found in your games. Open one, try to find the better move on the board, then read the explanation.
   Explanations marked "Written by AI" were checked by Stockfish; others are written from Stockfish's numbers.
5. **Scout.** Type an opponent's username to see what they usually play and get a briefing with extra lines.
6. **Drills.** Short puzzles made from your own mistakes. Answer on the board; right answers come back later, wrong ones sooner.
7. **Progress.** Your numbers over time, each with a plain explanation.

**If something goes wrong.** An import that cannot be read shows a message saying what to do (for example "download the PGN from the study's menu").
If the AI provider is busy, the app shows checked template explanations instead; nothing breaks.

## Part 2. Deployment runbook

### A. Run everything with Docker (one command)

```powershell
copy .env.example .env      # then edit .env: LLM_API_KEY (free Groq key), SECRET_KEY, ADMIN_USERNAME/ADMIN_PASSWORD
docker compose up --build   # builds the web app and the API, starts Postgres; open http://localhost:8000
```

`docker compose down` stops it (add `-v` to delete the database volume). Without an LLM key the app runs on the template explanations.

### B. Run without Docker

```powershell
pip install -r requirements.txt
cd frontend; npm ci; npm run build; cd ..
python -m uvicorn app.main:app --app-dir backend --port 8000
```
Needs Python 3.11+, Node 20, and a Stockfish binary (`STOCKFISH_PATH`). The Windows shortcut automates this (`scripts/SecondMind.ps1`).

### C. Tests and evaluation

```powershell
pytest -q                              # 180+ tests, offline fixtures, about 45 seconds
python eval/run_eval.py                # original evaluation set
python eval/run_a4_eval.py             # A4 additions: 100+ example sets, robustness, injection outputs
python eval/run_injection_live.py      # live prompt-injection test (needs LLM_API_KEY)
python eval/measure_deployed.py        # latency of the public site
```

### D. Public deployment (Render + Neon)

1. Render web service from the GitHub repository, runtime **Docker**, branch `main`, auto-deploy on push. Health check path `/health`.
2. Environment variables (Render dashboard, never in git): `DATABASE_URL` (Neon Postgres, `postgresql+psycopg://...`), `LLM_API_KEY`,
   `LLM_FALLBACKS`, `SECRET_KEY` (long random value so logins survive restarts), `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `LICHESS_TOKEN`, `CHESSCOM_CONTACT_EMAIL`.
3. Each push to `main` runs CI (tests, frontend build, Docker build); Render then rebuilds from the same Dockerfile.
4. The library courses are seeded at start-up; no manual data step is needed.

### E. Operations

| Task | How |
|---|---|
| Check health | `GET /health` (database, ECO index and LLM readiness) |
| See AI latency, cost, failures, fallbacks | Log in as admin, open `/api/admin/observability?days=7` |
| Rotate an API key | Change it in the Render dashboard; the service restarts |
| LLM provider down or rate limited | Nothing to do: the chain tries the next free model, then falls back to templates |
| Reset a user's password | Admin: `POST /api/admin/users/{id}/password` |
| Roll back a bad release | Render dashboard, "Rollback" to the previous deploy, or `git revert` and push |
| Back up data | Neon point-in-time restore; locally copy `repertoire.db` |
