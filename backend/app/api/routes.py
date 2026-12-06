"""REST API.

Thin layer: every route validates input, calls a tool or service, and returns
already-verified objects. No chess fact is created here.

Access control: every user route takes the logged-in user from the bearer token
(``auth.current_user``); a ``user_id`` sent by the client is ignored. Users can
only read and change their own repertoires, plus *read* library repertoires.
Admins publish the library.
"""

from __future__ import annotations

from datetime import datetime, timezone

import re

import chess
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import (
    current_user, hash_password, issue_token, public_user, require_admin, validate_new_account,
    verify_password,
)
from app.config import get_settings
from app.db import get_session
from app.llm import agent
from app.llm import client as llm_client
from app.models import Briefing as BriefingRow, Game, Leak, LineProgress, SavedReport, Quiz, Repertoire, RepertoireDeviation, Review, \
    UncoveredLine, User
from app.schemas import (
    AnalyzeRequest, LoginRequest, ProfileUpdate, QuizAnswer, RepertoireCreate, ScoutRequest, SignupRequest,
)
from app.services import analysis_jobs, compare, pipeline, report
from app.services.briefing import prepare
from app.services.delivery import briefing_ics
from app.tools import deviations, engine, masters, quiz, srs
from app.tools.annotate import annotate
from app.tools.openings import classify
from app.tools.pgn_utils import board_from_key, uci_to_san
from app.tools.pgn_input import default_name, friendly_issue, main_line, split_input, study_text
from app.tools.recommend import recommend_move
from app.tools.search import search as search_repertoires
from app.tools.repertoire import (detect_color_info, lines, 
    copy_repertoire, delete_repertoire, edit_node, import_lichess_study, import_moves_text, import_pgn,
    load_tree, preview, remove_move, save_tree, tree_to_json,
)

router = APIRouter()


# --- Access helpers -----------------------------------------------------------------


def _readable_rep(session: Session, rep_id: int, user: User) -> Repertoire:
    """Own repertoires, library repertoires, or anything for an admin."""
    rep = session.get(Repertoire, rep_id)
    if rep is None or not (rep.user_id == user.id or rep.is_library or user.role == "admin"):
        raise HTTPException(404, "repertoire not found")
    return rep


def _writable_rep(session: Session, rep_id: int, user: User) -> Repertoire:
    """Own repertoires; library repertoires only for admins."""
    rep = _readable_rep(session, rep_id, user)
    if rep.is_library and user.role != "admin":
        raise HTTPException(403, "Library repertoires are read-only: add it to your repertoires to edit it")
    if not rep.is_library and rep.user_id != user.id:
        raise HTTPException(403, "not your repertoire")
    return rep


def _line_counts(session: Session, rep_id: int, user_id: int | None) -> tuple[int, int]:
    """(lines in the repertoire, lines this user has learned)."""
    total = len(lines(load_tree(session, rep_id)))
    if user_id is None:
        return total, 0
    learned = session.scalar(select(func.count()).select_from(LineProgress).where(
        LineProgress.user_id == user_id, LineProgress.repertoire_id == rep_id, LineProgress.learned.is_(True))) or 0
    return total, min(learned, total)


def _rep_summary(r: Repertoire, owner: str | None = None, session: Session | None = None,
                 user_id: int | None = None) -> dict:
    """Card data for a repertoire; with a session it also includes the board preview and line progress."""
    extra = {}
    if session is not None:
        try:
            total, learned = _line_counts(session, r.id, user_id)
            extra = {"preview": preview(load_tree(session, r.id)), "lines_total": total, "lines_learned": learned}
        except Exception:  # a broken tree must never hide the whole list
            extra = {"preview": None, "lines_total": 0, "lines_learned": 0}
    return {**extra, "tags": [t for t in (r.tags or "").split(",") if t],"id": r.id, "name": r.name, "color": r.color, "status": r.status, "source": r.source_type,
            "intentional_gambit": r.intentional_gambit, "is_library": r.is_library,
            "description": r.description or "", "copied_from_id": r.copied_from_id, "owner": owner,
            "created_at": r.created_at.isoformat() if r.created_at else None}


def fen_key_of(fen: str) -> str:
    """First four fields of a FEN: the position without the move counters."""
    return " ".join(fen.split()[:4])


# --- Accounts -------------------------------------------------------------------------


@router.post("/auth/signup")
def signup(body: SignupRequest, session: Session = Depends(get_session)) -> dict:
    name = validate_new_account(body.username, body.password)
    if session.scalars(select(User).where(User.username == name)).first():
        raise HTTPException(409, "That username is taken")
    user = User(username=name, password_hash=hash_password(body.password), role="user",
                display_name=(body.display_name or body.username).strip(),
                lichess_username=body.lichess_username or None, chesscom_username=body.chesscom_username or None,
                rating=body.rating)
    session.add(user)
    session.commit()
    return {"token": issue_token(user.id), "user": public_user(user)}


@router.post("/auth/login")
def login(body: LoginRequest, session: Session = Depends(get_session)) -> dict:
    user = session.scalars(select(User).where(User.username == body.username.strip().lower())).first()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return {"token": issue_token(user.id), "user": public_user(user)}


@router.get("/auth/me")
def me(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    n = session.scalar(select(func.count()).select_from(Game).where(Game.user_id == user.id))
    return {**public_user(user), "games": n}


@router.patch("/auth/me")
def update_me(body: ProfileUpdate, user: User = Depends(current_user), session: Session = Depends(get_session)
              ) -> dict:
    user = session.merge(user)
    for field in ("display_name", "lichess_username", "chesscom_username", "rating"):
        value = getattr(body, field)
        if value is not None:
            setattr(user, field, value or None)
    session.commit()
    return public_user(user)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


@router.post("/auth/password")
def change_password(body: PasswordChange, user: User = Depends(current_user),
                    session: Session = Depends(get_session)) -> dict:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "Your current password is not correct")
    validate_new_account(user.username or "user", body.new_password)  # same length rule as sign-up
    user = session.merge(user)
    user.password_hash = hash_password(body.new_password)
    session.commit()
    return {"changed": True}


# --- Admin: users ---------------------------------------------------------------------------


@router.get("/admin/users")
def admin_users(admin: User = Depends(require_admin), session: Session = Depends(get_session)) -> list[dict]:
    counts = dict(session.execute(select(Repertoire.user_id, func.count()).group_by(Repertoire.user_id)).all())
    users = session.scalars(select(User).where(User.username.is_not(None)).order_by(User.created_at.desc())).all()
    return [{**public_user(u), "created_at": u.created_at.isoformat() if u.created_at else None,
             "repertoires": counts.get(u.id, 0)} for u in users]


@router.get("/admin/observability")
def admin_observability(days: int = 30, admin: User = Depends(require_admin),
                        session: Session = Depends(get_session)) -> dict:
    """AI observability: latency (p50/p95), tokens, cost, failures and fallbacks from the run log."""
    from app.services.observability import summarize

    return summarize(session, max(1, min(days, 365)))


class PasswordReset(BaseModel):
    new_password: str


@router.post("/admin/users/{user_id}/password")
def admin_reset_password(user_id: int, body: PasswordReset, admin: User = Depends(require_admin),
                         session: Session = Depends(get_session)) -> dict:
    target = session.get(User, user_id)
    if target is None or target.username is None:
        raise HTTPException(404, "user not found")
    validate_new_account(target.username, body.new_password)
    target.password_hash = hash_password(body.new_password)
    session.commit()
    return {"reset": True, "username": target.username}


# --- Repertoires ------------------------------------------------------------------------


def _save_rep(session: Session, owner_id: int, name: str, color: str, pgn: str | None, moves_text: str | None,
              study_url: str | None, intentional_gambit: bool, library: bool = False, description: str = "") -> dict:
    if color not in ("white", "black", "auto"):
        raise HTTPException(422, "Choose White or Black as the side you play.")
    # One text, whatever the user gave: a file, pasted moves or a study link. A PGN that merely
    # mentions a study link in its header is still a PGN (this used to be sent to Lichess and fail).
    text, study = split_input(pgn, moves_text, study_url)
    source = "pgn"
    if study:
        text, source = study_text(study), "study"
    if not text:
        raise HTTPException(422, "Paste your moves or a Lichess study link, or choose a PGN file.")
    certain = color != "auto"
    if color == "auto":
        probe = import_pgn(text, "white")  # only to see whether there is anything to import
        if any(n.user_move or n.opponent_moves for n in probe.nodes.values()):
            color, certain = detect_color_info(text)
        else:
            color, certain = "white", True  # nothing to ask about: the report below explains why
    if not certain:
        # A plain list of moves does not say which side it is for: ask instead of guessing.
        return {"id": None, "saved": False, "needs_color": True, "issues": [{
            "level": "info", "location": "file",
            "message": "Which side do you play? These moves do not say. Choose White or Black above and press Import again."}]}
    if not name.strip():
        # the study / event name from the file when the user left the name empty
        found = {k: v for k, v in re.findall(r'\[(StudyName|Event)\s+"([^"]+)"\]', text)}
        title = (found.get("StudyName") or found.get("Event", "").split(":")[0]).strip()
        name = title if title and title not in ("?", "Live Chess") else ""
    tree = import_pgn(text, color, name[:120])
    if not name.strip():
        tree.name = default_name(main_line(tree), color)  # e.g. "Caro-Kann Defense (Black)"
    issues = [{"level": i.level, "location": i.location, "message": friendly_issue(i.message)} for i in tree.issues]
    if not any(n.user_move or n.opponent_moves for n in tree.nodes.values()):
        # Nothing usable at all: say why instead of saving an empty repertoire.
        return {"id": None, "saved": False, "issues": issues or [
            {"level": "error", "location": "file", "message": "No chess moves were found in that text."}]}
    rep = save_tree(session, owner_id, tree, source, text, intentional_gambit)
    rep.is_library, rep.description = library, description
    session.commit()
    return {"id": rep.id, "saved": True, "issues": issues, "nodes": len(tree.nodes), "color": color,
            "name": rep.name}


@router.post("/repertoires")
def create_repertoire(body: RepertoireCreate, user: User = Depends(current_user),
                      session: Session = Depends(get_session)) -> dict:
    return _save_rep(session, user.id, body.name, body.color, body.pgn, body.moves_text, body.study_url,
                     body.intentional_gambit, description=body.description)


@router.post("/repertoires/upload")
async def upload_repertoire(name: str = Form(...), color: str = Form(...), intentional_gambit: bool = Form(False),
                            file: UploadFile = File(...), user: User = Depends(current_user),
                            session: Session = Depends(get_session)) -> dict:
    text = (await file.read()).decode("utf-8", errors="replace")
    return _save_rep(session, user.id, name, color, text, None, None, intentional_gambit)


@router.get("/repertoires")
def list_repertoires(q: str = "", user: User = Depends(current_user), session: Session = Depends(get_session)
                     ) -> list[dict]:
    reps = session.scalars(select(Repertoire).where(Repertoire.user_id == user.id,
                                                    Repertoire.is_library.is_(False))).all()
    return [{**_rep_summary(r, session=session, user_id=user.id), "match": why}
            for r, why in search_repertoires(session, list(reps), q)]


@router.get("/repertoires/{rep_id}/tree")
def repertoire_tree(rep_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    rep = _readable_rep(session, rep_id, user)
    tree = load_tree(session, rep_id)
    return {**tree_to_json(tree), **_rep_summary(rep), "preview": preview(tree, max_lines=24)}


class NodeEdit(BaseModel):
    fen_key: str
    user_move: str | None = None
    add_alternative: str | None = None
    add_opponent_move: str | None = None
    comment: str | None = None


@router.get("/repertoires/{rep_id}/lines")
def repertoire_lines(rep_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """Every line of a repertoire with the explanation notes and this user's progress on it."""
    rep = _readable_rep(session, rep_id, user)
    tree = load_tree(session, rep_id)
    progress = {p.line_id: p for p in session.scalars(select(LineProgress).where(
        LineProgress.user_id == user.id, LineProgress.repertoire_id == rep_id))}
    out = []
    for ln in lines(tree, detail=True):
        p = progress.get(ln["id"])
        out.append({**ln, "learned": bool(p and p.learned), "attempts": p.attempts if p else 0,
                    "mistakes": p.mistakes if p else 0})
    return {"id": rep.id, "name": rep.name, "color": rep.color, "description": rep.description or "",
            "tags": [t for t in (rep.tags or "").split(",") if t], "is_library": rep.is_library,
            "lines": out, "learned": sum(1 for x in out if x["learned"]), "total": len(out)}


class LineResult(BaseModel):
    learned: bool = False  # mark the line as learned (only ever turned on here)
    mistakes: int = 0


@router.post("/repertoires/{rep_id}/lines/{line_id}")
def record_line(rep_id: int, line_id: str, body: LineResult, user: User = Depends(current_user),
                session: Session = Depends(get_session)) -> dict:
    """Record one attempt at a line: add the mistakes made, and mark it learned when asked."""
    _readable_rep(session, rep_id, user)
    row = session.scalars(select(LineProgress).where(LineProgress.user_id == user.id,
                                                     LineProgress.repertoire_id == rep_id,
                                                     LineProgress.line_id == line_id)).first()
    if row is None:
        row = LineProgress(user_id=user.id, repertoire_id=rep_id, line_id=line_id, learned=False, attempts=0, mistakes=0)
        session.add(row)
    row.attempts += 1
    row.mistakes += max(0, body.mistakes)
    row.learned = row.learned or body.learned
    row.last_at = datetime.now(timezone.utc)
    session.commit()
    total, learned = _line_counts(session, rep_id, user.id)
    return {"line_id": line_id, "learned": row.learned, "attempts": row.attempts, "lines_total": total,
            "lines_learned": learned}


@router.get("/progress/lines")
def lines_progress(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """Overall counter for the Openings page: lines learned out of all lines in the courses shown."""
    reps = session.scalars(select(Repertoire).where((Repertoire.user_id == user.id) | Repertoire.is_library.is_(True))).all()
    total = learned = 0
    for r in reps:
        t, l = _line_counts(session, r.id, user.id)
        total += t
        learned += l
    return {"lines_total": total, "lines_learned": learned}


@router.patch("/repertoires/{rep_id}/nodes")
def patch_node(rep_id: int, body: NodeEdit, user: User = Depends(current_user),
               session: Session = Depends(get_session)) -> dict:
    _writable_rep(session, rep_id, user)
    try:
        row = edit_node(session, rep_id, body.fen_key, user_move=body.user_move,
                        add_alternative=body.add_alternative, add_opponent_move=body.add_opponent_move,
                        comment=body.comment)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"fen_key": row.fen_key, "user_move": row.user_move_uci, "alternatives": row.alternative_moves_json,
            "opponent_moves": row.opponent_moves_json}


class MoveRemoval(BaseModel):
    fen_key: str
    move: str


@router.post("/repertoires/{rep_id}/remove-move")
def delete_move(rep_id: int, body: MoveRemoval, user: User = Depends(current_user),
                session: Session = Depends(get_session)) -> dict:
    _writable_rep(session, rep_id, user)
    try:
        pruned = remove_move(session, rep_id, body.fen_key, body.move)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"removed_positions": pruned}


class RepertoireUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    intentional_gambit: bool | None = None


@router.patch("/repertoires/{rep_id}")
def update_repertoire(rep_id: int, body: RepertoireUpdate, user: User = Depends(current_user),
                      session: Session = Depends(get_session)) -> dict:
    rep = _writable_rep(session, rep_id, user)
    for field in ("name", "description", "intentional_gambit"):
        value = getattr(body, field)
        if value is not None:
            setattr(rep, field, value)
    session.commit()
    return _rep_summary(rep)


@router.delete("/repertoires/{rep_id}")
def remove_repertoire(rep_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)
                      ) -> dict:
    _writable_rep(session, rep_id, user)
    delete_repertoire(session, rep_id)
    return {"deleted": rep_id}


# --- Library (published by admins, readable and copyable by everyone) ----------------------


@router.get("/library")
def library(q: str = "", user: User = Depends(current_user), session: Session = Depends(get_session)) -> list[dict]:
    """Library repertoires, optionally filtered by words, an ECO code or a move sequence."""
    reps = session.scalars(select(Repertoire).where(Repertoire.is_library.is_(True))
                           .order_by(Repertoire.created_at.desc())).all()
    owner_ids = {r.user_id for r in reps}
    owners = {u.id: u.display_name or u.username
              for u in session.scalars(select(User).where(User.id.in_(owner_ids)))} if owner_ids else {}
    mine = {r.copied_from_id for r in session.scalars(select(Repertoire).where(Repertoire.user_id == user.id))}
    return [{**_rep_summary(r, owners.get(r.user_id), session, user.id), "in_my_repertoires": r.id in mine, "match": why}
            for r, why in search_repertoires(session, list(reps), q)]


@router.post("/library")
def publish(body: RepertoireCreate, admin: User = Depends(require_admin),
            session: Session = Depends(get_session)) -> dict:
    return _save_rep(session, admin.id, body.name, body.color, body.pgn, body.moves_text, body.study_url,
                     body.intentional_gambit, library=True, description=body.description)


class CopyRequest(BaseModel):
    name: str | None = None


@router.post("/library/{rep_id}/copy")
def add_to_my_repertoires(rep_id: int, body: CopyRequest | None = None, user: User = Depends(current_user),
                          session: Session = Depends(get_session)) -> dict:
    src = session.get(Repertoire, rep_id)
    if src is None or not src.is_library:
        raise HTTPException(404, "library repertoire not found")
    rep = copy_repertoire(session, rep_id, user.id, (body.name if body else None) or src.name)
    return _rep_summary(rep)


# --- Analysis, leaks, deviations -----------------------------------------------------------


@router.post("/analyze")
def analyze(body: AnalyzeRequest, depth: int | None = Query(None, ge=6, le=22),
            user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    if not (user.lichess_username or user.chesscom_username):
        raise HTTPException(422, "Link a Lichess or Chess.com username in your profile first")
    return pipeline.run_analysis(session, user.id, max_games=body.max_games, depth=depth).__dict__


@router.post("/analyze/start")
def analyze_start(body: AnalyzeRequest, user: User = Depends(current_user)) -> dict:
    """Start fetching and analysing in the background; poll /analyze/status for progress."""
    if not (user.lichess_username or user.chesscom_username):
        raise HTTPException(422, "Link a Lichess or Chess.com username first")
    return analysis_jobs.start(user.id, max_games=body.max_games)


@router.get("/analyze/status")
def analyze_status(user: User = Depends(current_user)) -> dict:
    return analysis_jobs.status(user.id) or {"state": "idle"}


@router.get("/compare")
def compare_deviation(repertoire_id: int, fen: str, played: str, user: User = Depends(current_user),
                      session: Session = Depends(get_session)) -> dict:
    """Split-screen comparison: what you play vs your repertoire vs Stockfish, with move symbols."""
    _readable_rep(session, repertoire_id, user)
    try:
        return compare.compare(session, user.id, repertoire_id, fen, played)
    except (ValueError, engine.EngineUnavailable) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/annotate")
def annotate_move(fen: str, move: str, book: bool = False, user: User = Depends(current_user)) -> dict:
    """Quality symbol for one move (practice feedback)."""
    try:
        return annotate(fen, move, depth=12, book=book)
    except (ValueError, engine.EngineUnavailable) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/my-openings")
def my_openings(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """The user's fetched games grouped by opening, each checked against their repertoires."""
    return pipeline.opening_overview(session, user.id)


@router.get("/leaks")
def get_leaks(user: User = Depends(current_user), session: Session = Depends(get_session)) -> list[dict]:
    out = []
    for lk in session.scalars(select(Leak).where(Leak.user_id == user.id)):
        out.append({"id": lk.id, "opening": lk.opening_name, "eco": lk.opening_eco, "color": lk.color,
                    "kind": lk.kind, "fen": lk.fen_before, "played": lk.played_move,
                    "played_san": uci_to_san(lk.fen_before, lk.played_move), "theory_move": lk.theory_move,
                    "theory_san": uci_to_san(lk.fen_before, lk.theory_move) if lk.theory_move else None,
                    "eval_loss_cp": lk.eval_loss_cp, "frequency": lk.frequency, "status": lk.status,
                    "gambit_id": lk.gambit_id})
    return sorted(out, key=lambda x: (x["kind"] == "gambit_note", -x["frequency"] * max(x["eval_loss_cp"], 1)))


@router.get("/report/saved")
def saved_report(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """The report built by the last background analysis (instant), plus how many leaks exist."""
    row = session.scalars(select(SavedReport).where(SavedReport.user_id == user.id)).first()
    n_leaks = session.scalar(select(func.count()).select_from(Leak).where(Leak.user_id == user.id)) or 0
    report_json = row.content_json if row else None
    if report_json:
        report_json = {**report_json, "leaks": _with_context(session, user, report_json.get("leaks", []))}
    return {"report": report_json, "leaks": n_leaks}


def _numbered(moves_san: list[str], first_ply: int = 0) -> str:
    """["e4","e5","Nf3"] -> "1.e4 e5 2.Nf3" (black's first move: "1...e5")."""
    out = []
    for i, san in enumerate(moves_san, start=first_ply):
        if i % 2 == 0:
            out.append(f"{i // 2 + 1}.{san}")
        else:
            out.append(f"{i // 2 + 1}...{san}" if not out else san)
    return " ".join(out)


def _with_context(session: Session, user: User, items: list[dict]) -> list[dict]:
    """Add to each weak spot what a player needs to understand it:

    * ``line``: the moves played from the start of a real game of theirs up to the position;
    * ``repertoire_moves``: what each of their own repertoires plays at this position.
    """
    reps = list(session.scalars(select(Repertoire).where(Repertoire.user_id == user.id, Repertoire.status == "active")))
    trees = {r.id: load_tree(session, r.id) for r in reps}
    out = []
    for item in items:
        extra: dict = {"line": "", "repertoire_moves": []}
        key = fen_key_of(item["position_fen"])
        leak = session.scalars(select(Leak).where(Leak.user_id == user.id, Leak.fen_before == item["position_fen"],
                                                  Leak.played_move == item["played"])).first()
        if leak is not None:
            for gid in leak.game_ids_json or []:
                game = session.scalars(select(Game).where(Game.user_id == user.id, Game.external_id == str(gid))).first()
                if game is None or len(game.moves_uci) < leak.ply:
                    continue
                board, sans = chess.Board(), []
                try:
                    for uci in game.moves_uci[: leak.ply - 1]:
                        mv = chess.Move.from_uci(uci)
                        sans.append(board.san(mv))
                        board.push(mv)
                except ValueError:
                    continue
                if fen_key_of(board.fen()) == key:  # the game really reached this position
                    extra["line"] = _numbered(sans)
                    extra["played_in"] = {"source": game.source, "url": game.url}
                    break
        for r in reps:
            if r.color != item["color"]:
                continue
            node = trees[r.id].nodes.get(key)
            if node and node.user_moves():
                extra["repertoire_moves"].append({"name": r.name, "id": r.id,
                                                  "moves": [uci_to_san(item["position_fen"], m) for m in node.user_moves()]})
        out.append({**item, **extra})
    return out


@router.post("/report/rebuild")
def rebuild_report(user: User = Depends(current_user)) -> dict:
    """Rebuild the report and quizzes in the background (no new download)."""
    return analysis_jobs.start(user.id, kind="report")


@router.get("/report")
def get_report(top: int = 8, mode: str = "full", depth: int | None = Query(None, ge=6, le=22),
               user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """Build a report synchronously (kept for scripts and the evaluation; the app uses /report/saved)."""
    if mode not in ("full", "template"):
        raise HTTPException(422, "only verified modes (full, template) are served to users")
    leaks = pipeline.stored_leaks(session, user.id)
    return report.build_gap_report(leaks, mode=mode, depth=depth, rating=user.rating, top=top,
                                   budget_s=analysis_jobs.LLM_BUDGET_S).model_dump(mode="json")


@router.get("/deviations")
def list_deviations(repertoire_id: int, sort: str = "games", user: User = Depends(current_user),
                    session: Session = Depends(get_session)) -> list[dict]:
    rep = _readable_rep(session, repertoire_id, user)
    devs = deviations.load_deviations(session, repertoire_id, rep.color, sort=sort)
    return [d.model_dump(mode="json") for d in devs]


@router.get("/deviations/{dev_id}")
def deviation_detail(dev_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)
                     ) -> dict:
    row = session.get(RepertoireDeviation, dev_id)
    if row is None:
        raise HTTPException(404, "deviation not found")
    rep = _readable_rep(session, row.repertoire_id, user)
    dev = next(d for d in deviations.load_deviations(session, rep.id, rep.color) if d.id == dev_id)
    fen = board_from_key(dev.node_fen).fen()
    board = chess.Board(fen)
    opening = classify([m.uci() for m in board.move_stack]) if board.move_stack else None
    with llm_client.time_budget(15):  # the user is waiting: fall back to the verified template quickly
        expl, docs, by = report.explain_deviation(dev, opening.name if opening else rep.name,
                                                  opening.eco if opening else None, user.rating)
    stats = masters.master_moves(fen)
    return {**dev.model_dump(mode="json"), "fen": fen, "repertoire_name": rep.name,
            "explanation": expl.explanation, "plan": expl.plan, "memory_aid": expl.memory_aid,
            "citations": [d.citation.model_dump() for d in docs if d.id in expl.citations],
            "generated_by": by, "master_stats": stats.model_dump(mode="json")}


@router.get("/uncovered")
def uncovered(repertoire_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)
              ) -> list[dict]:
    _readable_rep(session, repertoire_id, user)
    rows = session.scalars(select(UncoveredLine).where(UncoveredLine.repertoire_id == repertoire_id)
                           .order_by(UncoveredLine.games_count.desc()))
    out = []
    for r in rows:
        fen = board_from_key(r.node_fen_key).fen()
        after = chess.Board(fen)
        after.push_uci(r.opponent_move)
        out.append({"id": r.id, "fen": fen, "opponent_move": r.opponent_move,
                    "opponent_san": uci_to_san(fen, r.opponent_move), "games_count": r.games_count,
                    "suggested_reply": r.suggested_reply, "fen_after": after.fen(),
                    "suggested_san": uci_to_san(after.fen(), r.suggested_reply) if r.suggested_reply else None})
    return out


@router.get("/recommend")
def recommend(fen: str, side: str | None = None, gambit_id: str | None = None,
              depth: int | None = Query(None, ge=6, le=22), user: User = Depends(current_user)) -> dict:
    try:
        chess.Board(fen)
    except ValueError:
        raise HTTPException(422, "invalid FEN")
    return recommend_move(fen, side, gambit_id=gambit_id, depth=depth).model_dump(mode="json")


@router.get("/masters")
def master_stats(fen: str) -> dict:
    try:
        chess.Board(fen)
    except ValueError:
        raise HTTPException(422, "invalid FEN")
    return masters.master_moves(fen).model_dump(mode="json")


# --- Scouting and briefing ------------------------------------------------------------------


@router.post("/scout")
def scout_opponent(body: ScoutRequest, depth: int | None = Query(None, ge=6, le=22),
                   user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    briefing, bid = prepare(session, user.id, body.opponent, body.platform, depth=depth, max_games=body.max_games)
    return {"briefing_id": bid, **briefing.model_dump(mode="json")}


@router.get("/scout/games")
def scout_games(opponent: str, platform: str = "lichess", max_games: int = Query(200, ge=10, le=300),
                user: User = Depends(current_user)) -> dict:
    """The opponent's games for the board explorer (built in the browser, like an opening explorer)."""
    from app.tools.http import NotFoundError
    from app.tools.scouting import explorer_rows, fetch_opponent_games

    if platform not in ("lichess", "chesscom"):
        raise HTTPException(422, "platform must be lichess or chesscom")
    try:
        games = fetch_opponent_games(opponent.strip(), platform, max_games)
    except NotFoundError:
        raise HTTPException(404, f"No {platform} player called '{opponent}'")
    return {"opponent": opponent.strip(), "platform": platform, "count": len(games), "games": explorer_rows(games)}


@router.get("/scout/profile")
def scout_profile(opponent: str, platform: str = "lichess", depth: int | None = Query(12, ge=6, le=18),
                  user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """Engine-checked profile: repeated lines and recurring mistakes, each with a path for the board."""
    from app.tools.scouting import scout

    return scout(session, opponent.strip(), platform, depth=depth)


@router.get("/repertoire-moves")
def repertoire_moves(fen: str, user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """Your prepared moves in this exact position, from all your repertoires of the side to move."""
    from app.models import RepertoireNode
    from app.tools.pgn_utils import fen_key

    try:
        board = chess.Board(fen)
    except ValueError:
        raise HTTPException(422, "invalid FEN")
    color = "white" if board.turn == chess.WHITE else "black"
    reps = {r.id: r for r in session.scalars(select(Repertoire).where(
        Repertoire.user_id == user.id, Repertoire.color == color, Repertoire.is_library.is_(False)))}
    out = []
    if reps:
        nodes = session.scalars(select(RepertoireNode).where(RepertoireNode.repertoire_id.in_(list(reps)),
                                                             RepertoireNode.fen_key == fen_key(board)))
        for n in nodes:
            for kind, moves in (("main", [n.user_move_uci] if n.user_move_uci else []),
                                ("alternative", n.alternative_moves_json or [])):
                for u in moves:
                    out.append({"uci": u, "san": board.san(chess.Move.from_uci(u)), "kind": kind,
                                "repertoire": reps[n.repertoire_id].name, "repertoire_id": n.repertoire_id})
    return {"color": color, "moves": out}


def _own_briefing(session: Session, briefing_id: int, user: User) -> BriefingRow:
    row = session.get(BriefingRow, briefing_id)
    if row is None or (row.user_id != user.id and user.role != "admin"):
        raise HTTPException(404, "briefing not found")
    return row


@router.get("/briefing/{briefing_id}")
def get_briefing(briefing_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)
                 ) -> dict:
    row = _own_briefing(session, briefing_id, user)
    return {"briefing_id": row.id, "created_at": row.created_at.isoformat(), **row.content_json}


@router.get("/briefing/{briefing_id}/ics", response_class=PlainTextResponse)
def get_briefing_ics(briefing_id: int, game_time: datetime, user: User = Depends(current_user),
                     session: Session = Depends(get_session)) -> str:
    row = _own_briefing(session, briefing_id, user)
    return briefing_ics(row.opponent, briefing_id, game_time)


# --- Training ---------------------------------------------------------------------------------


@router.post("/quiz/generate")
def generate_quizzes(depth: int | None = Query(None, ge=6, le=22), user: User = Depends(current_user),
                     session: Session = Depends(get_session)) -> dict:
    """Create quizzes from the costliest open leaks and schedule them (no LLM involved)."""
    return {"created": analysis_jobs.make_quizzes(session, user.id)}


@router.get("/quiz/summary")
def quiz_summary(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    """Counts for the Train page: due now, total, answered, correct, and open leaks to train."""
    now = datetime.now(timezone.utc)
    reviews = session.scalars(select(Review).where(Review.user_id == user.id)).all()

    def due(r):
        d = r.due_at if r.due_at.tzinfo else r.due_at.replace(tzinfo=timezone.utc)
        return d <= now
    graded = [r for r in reviews if r.last_result is not None]
    open_leaks = session.scalar(select(func.count()).select_from(Leak).where(
        Leak.user_id == user.id, Leak.status == "open", Leak.kind != "gambit_note")) or 0
    upcoming = sorted(r.due_at for r in reviews if not due(r))
    return {"due": sum(1 for r in reviews if due(r)), "total": len(reviews), "answered": len(graded),
            "correct": sum(1 for r in graded if (r.last_result or 0) >= 3), "open_leaks": open_leaks,
            "next_due": upcoming[0].isoformat() if upcoming else None}


@router.get("/quiz/next")
def next_quiz(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    due = srs.get_due(session, user.id, limit=1)
    if not due:
        return {"quiz": None}
    q = due[0]
    return {"quiz": {"id": q.id, "fen": q.fen, "question": quiz.display_question(q), "gambit_id": q.gambit_id}}


@router.post("/quiz/{quiz_id}/answer")
def answer_quiz(quiz_id: int, body: QuizAnswer, user: User = Depends(current_user),
                session: Session = Depends(get_session)) -> dict:
    q = session.get(Quiz, quiz_id)
    if q is None or not session.scalars(select(Review).where(Review.quiz_id == quiz_id,
                                                             Review.user_id == user.id)).first():
        raise HTTPException(404, "quiz not found")
    correct = quiz.check_answer(q, body.move_uci)
    review = srs.grade_review(session, quiz_id, user.id, 5 if correct else 1)
    return {"correct": correct, "correct_move": q.correct_move_uci,
            "correct_san": uci_to_san(q.fen, q.correct_move_uci), "accepted": q.accepted_moves_json,
            "explanation": quiz.display_explanation(q), "next_due": review.due_at.isoformat(), "interval_days": review.interval_days}


@router.get("/progress")
def progress(user: User = Depends(current_user), session: Session = Depends(get_session)) -> dict:
    leaks = session.scalars(select(Leak).where(Leak.user_id == user.id)).all()
    reviews = session.scalars(select(Review).where(Review.user_id == user.id)).all()
    graded = [r for r in reviews if r.last_result is not None]
    real = [lk for lk in leaks if lk.kind != "gambit_note"]
    return {
        "open_leaks": sum(1 for lk in real if lk.status == "open"),
        "plugged_leaks": sum(1 for lk in real if lk.status == "plugged"),
        "avg_opening_loss_cp": round(sum(lk.eval_loss_cp for lk in real) / len(real), 1) if real else 0,
        "repeat_mistake_rate": round(sum(1 for lk in real if lk.frequency > 1) / len(real), 2) if real else 0,
        "quizzes": len(reviews),
        "quiz_accuracy": round(sum(1 for r in graded if r.last_result >= 3) / len(graded), 2) if graded else None,
        "as_of": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/engine/status")
def engine_status() -> dict:
    s = get_settings()
    import os

    from app.db import engine as db_engine

    return {"stockfish": engine.is_available(), "llm": s.llm_enabled, "provider": s.llm_provider,
            "offline": s.offline, "app": "SecondMind",
            "database": db_engine.dialect.name,  # "postgresql" (Neon) or "sqlite" - never the address
            "version": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7] or "local"}
