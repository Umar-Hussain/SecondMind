"""Stock the opening library with ready-made courses.

Each course is built from the Lichess ECO tables (about 3,900 named lines, CC0), so it needs no
internet and no hand-written move lists:

* the course starts with a fixed set of opening moves (``prefix``), e.g. 1.e4 c6 for the Caro-Kann;
* below it, at every position where the *player* is to move, the course teaches the move that
  the most ECO lines continue with (the main line of the opening);
* at every position where the *opponent* moves, the course keeps their few most common replies,
  so each course is a handful of lines (up to ``MAX_LINES``) the player can learn one by one.

A note (opening name) is attached to the player's moves, shown by the trainer as the explanation.
Seeding is idempotent: a course whose name already exists in the library is skipped.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from functools import lru_cache

import chess
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR
from app.models import Repertoire
from app.tools.openings import _eco_files, _pos_key, _table
from app.tools.pgn_utils import fen_key
from app.tools.repertoire import Node, RepTree, lines, save_tree

MAX_LINES = 42
COURSE_FILES = DATA_DIR / "courses"  # extra courses built from the Lichess open database (CC0)

# name, colour the player plays, opening moves, one-line pitch, style tags
COURSES: list[tuple[str, str, str, str, str]] = [
    # ---- as White
    ("Italian Game", "white", "e4 e5 Nf3 Nc6 Bc4", "Classical development and quick attacks on f7. Easy to learn, rich in tactics.", "Positional,Tactical,Easy"),
    ("Ruy Lopez", "white", "e4 e5 Nf3 Nc6 Bb5", "The Spanish Game: slow pressure on the e5 pawn that has lasted for centuries.", "Positional,Bookworm"),
    ("Scotch Game", "white", "e4 e5 Nf3 Nc6 d4", "Open the centre at once and gain space and activity.", "Tactical,Aggressive,Easy"),
    ("King's Gambit", "white", "e4 e5 f4", "The romantic classic: sacrifice a pawn for a fast attack.", "Tactical,Aggressive"),
    ("Vienna Game", "white", "e4 e5 Nc3", "A flexible way to fight for the centre while keeping f4 in reserve.", "Positional,Easy"),
    ("Bishop's Opening", "white", "e4 e5 Bc4", "Early bishop development with many ways to transpose.", "Positional,Easy"),
    ("Evans Gambit", "white", "e4 e5 Nf3 Nc6 Bc4 Bc5 b4", "Give a pawn for the centre and a strong attack.", "Tactical,Aggressive"),
    ("Danish Gambit", "white", "e4 e5 d4 exd4 c3", "Two pawns for lightning development and open lines against the king.", "Tactical,Aggressive"),
    ("Queen's Gambit", "white", "d4 d5 c4", "The most classical opening for White: fight for the centre with c4.", "Positional,Bookworm"),
    ("London System", "white", "d4 d5 Bf4", "A solid set-up you can play against almost anything.", "Positional,Easy"),
    ("Catalan Opening", "white", "d4 Nf6 c4 e6 g3", "A fianchettoed bishop pressures the long diagonal.", "Positional,Bookworm"),
    ("English Opening", "white", "c4", "Control the centre from the flank and keep your options open.", "Positional,Bookworm"),
    ("Reti Opening", "white", "Nf3 d5 c4", "A hypermodern start that fights for d5 with pieces and pawns.", "Positional"),
    ("Sicilian Alapin", "white", "e4 c5 c3", "Avoid the heavy Sicilian theory and build a big centre.", "Positional,Easy"),
    # ---- as Black
    ("Caro-Kann Defence", "black", "e4 c6", "Rock-solid: support ...d5 with the c-pawn and keep a healthy structure.", "Positional,Defensive,Easy"),
    ("French Defence", "black", "e4 e6", "A sturdy pawn chain and counterplay against the white centre.", "Positional,Defensive"),
    ("Sicilian Najdorf", "black", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6", "The sharpest and most popular reply to 1.e4.", "Tactical,Aggressive,Bookworm"),
    ("Scandinavian Defence", "black", "e4 d5", "Challenge the e4 pawn right away. Few theory lines to learn.", "Positional,Easy"),
    ("Pirc Defence", "black", "e4 d6 d4 Nf6 Nc3 g6", "Let White build a centre, then strike at it from the flanks.", "Positional,Defensive"),
    ("Alekhine's Defence", "black", "e4 Nf6", "Invite the white pawns forward and attack them.", "Tactical,Aggressive"),
    ("Petrov Defence", "black", "e4 e5 Nf3 Nf6", "Symmetry and safety: counter-attack e4 immediately.", "Positional,Defensive,Easy"),
    ("Queen's Gambit Declined", "black", "d4 d5 c4 e6", "Decline the pawn and keep a solid centre.", "Positional,Defensive"),
    ("Slav Defence", "black", "d4 d5 c4 c6", "Defend d5 with the c-pawn and keep the bishop outside the chain.", "Positional,Defensive,Easy"),
    ("King's Indian Defence", "black", "d4 Nf6 c4 g6", "Let White take the centre, then attack it with a kingside storm.", "Tactical,Aggressive,Bookworm"),
    ("Nimzo-Indian Defence", "black", "d4 Nf6 c4 e6 Nc3 Bb4", "Pin the knight and fight for e4 with pieces.", "Positional,Bookworm"),
    ("Dutch Defence", "black", "d4 f5", "Take e4 under control from move one and play for a win.", "Tactical,Aggressive"),
    ("Anti-London", "black", "d4 d5 Bf4 c5", "Meet the London System with an active 2...c5 and hit b2.", "Positional,Easy"),
]


@lru_cache(maxsize=1)
def _eco_lines() -> list[tuple[str, list[str]]]:
    """Every ECO entry as (name, [uci moves])."""
    out = []
    for path in _eco_files():
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                board, ucis = chess.Board(), []
                for tok in row["pgn"].split():
                    if tok.endswith("."):
                        continue
                    try:
                        mv = board.parse_san(tok)
                    except ValueError:
                        ucis = []
                        break
                    ucis.append(mv.uci())
                    board.push(mv)
                if ucis:
                    out.append((row["name"], ucis))
    return out


def _uci_prefix(san_moves: str) -> list[str]:
    board, out = chess.Board(), []
    for tok in san_moves.split():
        mv = board.parse_san(tok)
        out.append(mv.uci())
        board.push(mv)
    return out


def build_course_tree(name: str, color: str, prefix_san: str, branching: int = 3) -> RepTree:
    """The repertoire tree for one course (see the module docstring)."""
    prefix = _uci_prefix(prefix_san)
    mine = chess.WHITE if color == "white" else chess.BLACK
    games = [ucis for _, ucis in _eco_lines() if ucis[: len(prefix)] == prefix]
    # How many ECO lines pass through each (position, move).
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for ucis in games:
        board = chess.Board()
        for uci in ucis:
            counts[fen_key(board)][uci] += 1
            board.push_uci(uci)
    table = _table()
    tree = RepTree(color=color, name=name)

    def add(board: chess.Board, parent: str | None, ply: int) -> None:
        key = fen_key(board)
        if key in tree.nodes:
            return  # a transposition: the rest of this branch is already built
        node = Node(fen_key=key, parent=parent)
        if ply < len(prefix):
            options = [prefix[ply]]
        else:
            ranked = sorted(counts.get(key, {}).items(), key=lambda kv: -kv[1])
            options = [u for u, _ in ranked[: (1 if board.turn == mine else branching)]]
        options = [u for u in options if chess.Move.from_uci(u) in board.legal_moves]
        if not options:
            return
        tree.nodes[key] = node
        if board.turn == mine:
            node.user_move = options[0]
            after = board.copy()
            after.push_uci(options[0])
            info = table.get(_pos_key(after))
            if info:
                node.comment = f"{board.san(chess.Move.from_uci(options[0]))} leads to the {info[1]}."
        else:
            node.opponent_moves = options
        for uci in options:
            nxt = board.copy()
            nxt.push_uci(uci)
            add(nxt, key, ply + 1)

    add(chess.Board(), None, 0)
    return tree


def tree_from_course_file(data: dict) -> RepTree:
    """Tree for a course stored by ``scripts/build_explorer_courses.py``: its lines, and one note
    (play frequency and score from real games) on each of the player's moves."""
    mine = chess.WHITE if data["color"] == "white" else chess.BLACK
    tree = RepTree(color=data["color"], name=data["name"])
    for line in data["lines"]:
        board, parent = chess.Board(), None
        for uci in line:
            key = fen_key(board)
            node = tree.nodes.setdefault(key, Node(fen_key=key, parent=parent))
            if board.turn == mine:
                node.user_move = node.user_move or uci
            elif uci not in node.opponent_moves:
                node.opponent_moves.append(uci)
            parent = key
            board.push_uci(uci)
    for key, note in data.get("notes", {}).items():
        if key in tree.nodes:
            tree.nodes[key].comment = note
    return tree


def seed_library(session: Session) -> int:
    """Create the missing courses. Returns how many were added."""
    have = set(session.scalars(select(Repertoire.name).where(Repertoire.is_library.is_(True))))
    added = 0
    for path in sorted(COURSE_FILES.glob("*.json")) if COURSE_FILES.exists() else []:
        if path.name.startswith("_"):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["name"] in have or not data.get("lines"):
            continue
        rep = save_tree(session, None, tree_from_course_file(data), "generated")
        rep.is_library, rep.tags = True, data.get("tags", "")
        rep.description = f"{data['description']} (Source: Lichess open database, CC0.)"
        session.commit()
        have.add(data["name"])
        added += 1
    for name, color, prefix, pitch, tags in COURSES:
        if name in have:
            continue
        tree = None
        for branching in (3, 2, 1):
            tree = build_course_tree(name, color, prefix, branching)
            if 1 <= len(lines(tree, cap=MAX_LINES + 1)) <= MAX_LINES:
                break
        if tree is None or not tree.nodes:
            continue
        rep = save_tree(session, None, tree, "generated")
        rep.is_library, rep.description, rep.tags = True, pitch, tags
        session.commit()
        added += 1
    return added
