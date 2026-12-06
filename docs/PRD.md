# Product requirements document: SecondMind

**Team:** Umar Hussain (23I-0701), Hamza Rizwan (23I-0564), Section B · AI-4009 Generative AI · Pure Product track

## 1. Problem and product

Club players (about 1000-2000 Elo) prepare openings alone with an engine and a database. Nothing tells them
*where their own games leave their preparation* or *which mistakes keep repeating*. SecondMind acts as a
chess "second": it reads the player's games, compares them with their repertoire, ranks the costly habits,
explains the fix with checked facts, and trains the fix with spaced repetition.

## 2. Users

| User | Need | Success looks like |
|---|---|---|
| Club player (primary) | Know which opening mistakes cost the most and fix them | Fewer repeat mistakes; drills answered correctly |
| Improving junior / academy student | Learn an opening line by line | Lines learned counter rises |
| Coach | See a student's recurring gaps | Open the student's weak-spot list in minutes |
| Admin (us) | Publish library courses, manage accounts | Library grows without redeploying |

## 3. Features and acceptance criteria

| ID | Feature | Acceptance criteria |
|---|---|---|
| F1 | Accounts | A user can sign up, log in, change password and display name; passwords are stored only as salted hashes; a user never sees another user's data (tested in `test_auth_library.py`) |
| F2 | Opening Trainer and library | 47 ready-made courses are listed with search, side filter and sort; opening a course lets the user **Learn** (arrows and notes) and **Practice** (no arrows, hints) by clicking or dragging pieces; finished lines are counted per user |
| F3 | Import own repertoire | PGN with variations, plain move list, Lichess study link or file upload; a mis-pasted input gives a plain-language message, never a server error (37 hostile inputs handled) |
| F4 | Game Check (repertoire deviations) | After the user enters a Lichess or Chess.com username, games are fetched in the background with a progress bar; deviations are ranked by number of games, with the move played, the repertoire move and the better move, judged by Stockfish |
| F5 | Weak Spots | Recurring mistakes are listed with frequency and pawns lost, each as a small puzzle (find the better move) followed by a checked explanation; intended gambit moves are never flagged |
| F6 | Scout | For an opponent username, show their opening habits and a preparation briefing with extra lines and a calendar file |
| F7 | Drills | Each weak spot becomes a puzzle; answers are scored; correct answers return later, wrong ones sooner (SM-2) |
| F8 | Progress | Open versus fixed weak spots, average loss, repeat-mistake rate, drill accuracy, each explained in plain words |
| F9 | Safe AI text | No explanation shown to a user contains an illegal move, an engine-unverified move or an unretrieved citation; otherwise the template text is shown |
| F10 | Observability | Every LLM and tool call is logged with model, prompt version, latency, tokens and errors; an admin can read a summary |
| F11 | One-click local use | A Windows shortcut starts the whole system offline on SQLite |

## 4. Non-functional requirements

| Requirement | Target | Evidence |
|---|---|---|
| Availability | Public link reachable during evaluation | Render deployment; `/health` check |
| Latency | Page data under 1 s median; analysis runs in the background | `docs/PRODUCT_EVALUATION_REPORT.md` section 4 |
| Cost | Zero marginal cost on free tiers; paid-model cost reported | Section 4 of the report |
| Privacy | No email, password or token in prompts, logs or the repository | Section 5 of the report; `.gitignore`; secret scan |
| Robustness | Provider failure, rate limit or bad input never shows a stack trace | `test_llm_chain.py`, `test_import_inputs.py`, `test_speed_budget.py` |

## 5. Out of scope

Playing games against the computer, video lessons, mobile apps, payment processing (the business model is a proposal; no billing is built).
Concept clustering, chat tutor and image import were in the A3 plan and were **dropped** to put the time into evaluation, robustness
and the Opening Trainer (see the scope-change list in the paper, section 7).
