# SecondMind API

Interactive documentation (Swagger UI) is served by the app at `/docs`, ReDoc at `/redoc`, and the machine-readable OpenAPI 3 file is [`openapi.json`](openapi.json) (regenerate with `python -c "from app.main import app; import json; print(json.dumps(app.openapi()))"` from `backend/`).

**Authentication.** `POST /api/auth/signup` or `/api/auth/login` returns a bearer token; send it as `Authorization: Bearer <token>`. Admin endpoints need an admin account. Errors are JSON `{"detail": "plain-language message"}` with 4xx codes (422 invalid input, 429 and 502 for upstream problems with a hint), never a stack trace.

**Base path:** `/api`. Health: `GET /health`.

46 paths in total, grouped by area:

## admin

| Method | Path | Purpose |
|---|---|---|
| GET | `/admin/observability` | Admin Observability |
| GET | `/admin/users` | Admin Users |
| POST | `/admin/users/{user_id}/password` | Admin Reset Password |

## analyze

| Method | Path | Purpose |
|---|---|---|
| POST | `/analyze` | Analyze |
| POST | `/analyze/start` | Analyze Start |
| GET | `/analyze/status` | Analyze Status |

## annotate

| Method | Path | Purpose |
|---|---|---|
| GET | `/annotate` | Annotate Move |

## auth

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/login` | Login |
| GET | `/auth/me` | Me |
| PATCH | `/auth/me` | Update Me |
| POST | `/auth/password` | Change Password |
| POST | `/auth/signup` | Signup |

## briefing

| Method | Path | Purpose |
|---|---|---|
| GET | `/briefing/{briefing_id}` | Get Briefing |
| GET | `/briefing/{briefing_id}/ics` | Get Briefing Ics |

## compare

| Method | Path | Purpose |
|---|---|---|
| GET | `/compare` | Compare Deviation |

## deviations

| Method | Path | Purpose |
|---|---|---|
| GET | `/deviations` | List Deviations |
| GET | `/deviations/{dev_id}` | Deviation Detail |

## engine

| Method | Path | Purpose |
|---|---|---|
| GET | `/engine/status` | Engine Status |

## health

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health |

## leaks

| Method | Path | Purpose |
|---|---|---|
| GET | `/leaks` | Get Leaks |

## library

| Method | Path | Purpose |
|---|---|---|
| GET | `/library` | Library |
| POST | `/library` | Publish |
| POST | `/library/{rep_id}/copy` | Add To My Repertoires |

## masters

| Method | Path | Purpose |
|---|---|---|
| GET | `/masters` | Master Stats |

## my-openings

| Method | Path | Purpose |
|---|---|---|
| GET | `/my-openings` | My Openings |

## progress

| Method | Path | Purpose |
|---|---|---|
| GET | `/progress` | Progress |
| GET | `/progress/lines` | Lines Progress |

## quiz

| Method | Path | Purpose |
|---|---|---|
| POST | `/quiz/generate` | Generate Quizzes |
| GET | `/quiz/next` | Next Quiz |
| GET | `/quiz/summary` | Quiz Summary |
| POST | `/quiz/{quiz_id}/answer` | Answer Quiz |

## recommend

| Method | Path | Purpose |
|---|---|---|
| GET | `/recommend` | Recommend |

## repertoire-moves

| Method | Path | Purpose |
|---|---|---|
| GET | `/repertoire-moves` | Repertoire Moves |

## repertoires

| Method | Path | Purpose |
|---|---|---|
| GET | `/repertoires` | List Repertoires |
| POST | `/repertoires` | Create Repertoire |
| POST | `/repertoires/upload` | Upload Repertoire |
| DELETE | `/repertoires/{rep_id}` | Remove Repertoire |
| PATCH | `/repertoires/{rep_id}` | Update Repertoire |
| GET | `/repertoires/{rep_id}/lines` | Repertoire Lines |
| POST | `/repertoires/{rep_id}/lines/{line_id}` | Record Line |
| PATCH | `/repertoires/{rep_id}/nodes` | Patch Node |
| POST | `/repertoires/{rep_id}/remove-move` | Delete Move |
| GET | `/repertoires/{rep_id}/tree` | Repertoire Tree |

## report

| Method | Path | Purpose |
|---|---|---|
| GET | `/report` | Get Report |
| POST | `/report/rebuild` | Rebuild Report |
| GET | `/report/saved` | Saved Report |

## scout

| Method | Path | Purpose |
|---|---|---|
| POST | `/scout` | Scout Opponent |
| GET | `/scout/games` | Scout Games |
| GET | `/scout/profile` | Scout Profile |

## uncovered

| Method | Path | Purpose |
|---|---|---|
| GET | `/uncovered` | Uncovered |
