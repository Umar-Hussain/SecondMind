"""Build extra opening courses from the Lichess open database (CC0) and save them as JSON.

    python scripts/build_explorer_courses.py            # builds every course that is missing
    python scripts/build_explorer_courses.py "Dragon"   # only courses whose name contains the text

For each course the script walks the opening with the public Lichess explorer
(games of players rated 1600-2200, blitz to classical):

* at a position where the *opponent* moves it keeps their two most common replies (a third if very common);
* at a position where the *player* moves it keeps the single move with the best real score
  among the moves that are played often enough to matter;
* it stops when positions become too rare, or after ``DEPTH`` plies past the opening moves.

The result (moves, one short note per player move, source credit) goes to
``backend/data/courses/<slug>.json``; ``library_seed.py`` loads those files, so the app itself
never needs the internet for them. The explorer requires the Lichess token from ``.env``.
Data credit: Lichess open database, CC0 (https://database.lichess.org).
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import chess  # noqa: E402

from app.config import get_settings  # noqa: E402

OUT = ROOT / "backend" / "data" / "courses"
CACHE = OUT / "_explorer_cache.json"

DEPTHS = (10, 8, 6)  # plies past the opening moves; a shallower try is used if a course has too many lines
MIN_SHARE_PLAYER = 0.08  # a player move must be at least this share of the games at that position
MIN_SHARE_OPPONENT = 0.07
MIN_GAMES = 8000  # positions with fewer games are not expanded
MAX_LINES = 40
FILTERS = {"ratings": "1600,1800,2000,2200", "speeds": "blitz,rapid,classical"}

# name, colour the player plays, opening moves, one-line pitch, style tags
COURSES = [
    ("Smith-Morra Gambit", "white", "e4 c5 d4 cxd4 c3", "Offer a pawn against the Sicilian for fast development and a lasting initiative.", "Tactical,Aggressive,Easy"),
    ("Trompowsky Attack", "white", "d4 Nf6 Bg5", "Pin the knight at once and take your opponent out of their preparation.", "Positional,Tactical,Easy"),
    ("Colle System", "white", "d4 d5 Nf3 Nf6 e3", "A simple set-up that aims for a kingside attack with e4.", "Positional,Easy"),
    ("Bird's Opening", "white", "f4", "Control e5 from the flank and play for a kingside initiative.", "Aggressive,Easy"),
    ("Four Knights Game", "white", "e4 e5 Nf3 Nc6 Nc3 Nf6", "Solid, symmetrical development with plenty of room to outplay your opponent.", "Positional,Easy"),
    ("Vienna Gambit", "white", "e4 e5 Nc3 Nf6 f4", "Strike in the centre with f4 and open lines for your pieces.", "Tactical,Aggressive"),
    ("Jobava London", "white", "d4 Nf6 Nc3 d5 Bf4", "A sharper London: develop fast and aim for an attack on the queenside.", "Tactical,Aggressive,Easy"),
    ("Grand Prix Attack", "white", "e4 c5 Nc3 Nc6 f4", "Skip the heavy Sicilian theory and attack the kingside.", "Tactical,Aggressive,Easy"),
    ("Giuoco Pianissimo", "white", "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3", "The quiet Italian: build slowly, keep the tension, win the long game.", "Positional,Easy"),
    ("Advance Variation vs Caro-Kann", "white", "e4 c6 d4 d5 e5", "Gain space against the Caro-Kann and squeeze your opponent.", "Positional,Easy"),
    ("Grunfeld Defence", "black", "d4 Nf6 c4 g6 Nc3 d5", "Let White build a big centre, then attack it from every side.", "Tactical,Aggressive,Bookworm"),
    ("Modern Benoni", "black", "d4 Nf6 c4 c5 d5 e6", "An unbalanced fight: pressure on the queenside against White's centre.", "Tactical,Aggressive"),
    ("Benko Gambit", "black", "d4 Nf6 c4 c5 d5 b5", "Sacrifice a pawn for lasting pressure on the queenside files.", "Positional,Aggressive,Bookworm"),
    ("Budapest Gambit", "black", "d4 Nf6 c4 e5", "A surprise gambit that gives you quick piece activity.", "Tactical,Aggressive"),
    ("Philidor Defence", "black", "e4 e5 Nf3 d6", "A solid, flexible defence with a firm grip on e5.", "Positional,Defensive,Easy"),
    ("Sicilian Dragon", "black", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6", "Fianchetto the bishop and fight for the initiative against White's attack.", "Tactical,Aggressive,Bookworm"),
    ("Sicilian Sveshnikov", "black", "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5", "Accept a weak d5 square for active pieces and counterplay.", "Tactical,Aggressive,Bookworm"),
    ("Two Knights Defence", "black", "e4 e5 Nf3 Nc6 Bc4 Nf6", "Counter-attack at once instead of defending passively.", "Tactical,Aggressive"),
    ("Modern Defence", "black", "e4 g6", "Let White occupy the centre, then undermine it with the fianchettoed bishop.", "Positional,Defensive"),
    ("Queen's Indian Defence", "black", "d4 Nf6 c4 e6 Nf3 b6", "Control e4 with the bishop on b7 and keep a flexible, safe structure.", "Positional,Defensive"),
]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def uci_path(san_moves: str) -> list[str]:
    board, out = chess.Board(), []
    for tok in san_moves.split():
        mv = board.parse_san(tok)
        out.append(mv.uci())
        board.push(mv)
    return out


_cache: dict[str, dict] = json.loads(CACHE.read_text()) if CACHE.exists() else {}
_calls = 0


def explorer(fen: str) -> dict:
    """Lichess explorer answer for a position (cached on disk; polite and patient)."""
    global _calls
    key = " ".join(fen.split()[:4])
    if key in _cache:
        return _cache[key]
    q = urllib.parse.urlencode({"fen": fen, "moves": 8, "topGames": 0, "recentGames": 0, **FILTERS})
    req = urllib.request.Request("https://explorer.lichess.ovh/lichess?" + q, headers={
        "Authorization": "Bearer " + get_settings().lichess_token, "User-Agent": "SecondMind-course-builder"})
    for attempt in range(6):
        try:
            data = json.load(urllib.request.urlopen(req, timeout=40))
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(65)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError("explorer did not answer")
    _calls += 1
    slim = {"white": data["white"], "draws": data["draws"], "black": data["black"],
            "moves": [{"uci": m["uci"], "san": m["san"], "white": m["white"], "draws": m["draws"], "black": m["black"]} for m in data["moves"]]}
    _cache[key] = slim
    if _calls % 25 == 0:
        CACHE.write_text(json.dumps(_cache))
    time.sleep(0.35)
    return slim


def games(m: dict) -> int:
    return m["white"] + m["draws"] + m["black"]


def score_for(m: dict, color: str) -> float:
    n = games(m) or 1
    return ((m["white"] if color == "white" else m["black"]) + m["draws"] / 2) / n


def build(name: str, color: str, prefix_san: str, pitch: str, tags: str, depth: int = 10) -> dict:
    """Walk the opening and collect the lines and one note per player move."""
    prefix = uci_path(prefix_san)
    mine = chess.WHITE if color == "white" else chess.BLACK
    lines: list[list[str]] = []
    notes: dict[str, str] = {}  # fen_key -> note on the player's move at that position

    def walk(board: chess.Board, moves: list[str]) -> None:
        ply = len(moves)
        if ply < len(prefix):
            options = [prefix[ply]]
            stats = None
        else:
            stats = explorer(board.fen())
            total = games(stats) or 1
            if ply >= len(prefix) + depth or total < MIN_GAMES or not stats["moves"]:
                options = []
            elif board.turn == mine:
                cands = [m for m in stats["moves"] if games(m) / total >= MIN_SHARE_PLAYER and games(m) >= 1000]
                best = max(cands, key=lambda m: (round(score_for(m, color), 3), games(m)), default=None)
                options = [best["uci"]] if best else []
                if best:
                    key = " ".join(board.fen().split()[:4])
                    notes[key] = (f"{best['san']} is played in {round(100 * games(best) / total)}% of games here "
                                  f"and scores {round(100 * score_for(best, color))}% for {color.capitalize()}.")
            else:
                cands = [m for m in stats["moves"] if games(m) / total >= MIN_SHARE_OPPONENT and games(m) >= 1500]
                options = [m["uci"] for m in cands[:2]]  # the two most common replies
                if len(cands) >= 3 and games(cands[2]) / total >= 0.25:
                    options.append(cands[2]["uci"])  # a third only when it is really common
        if not options:
            if moves:
                lines.append(moves)
            return
        for uci in options:
            board.push_uci(uci)
            walk(board, moves + [uci])
            board.pop()

    walk(chess.Board(), [])
    return {"name": name, "color": color, "prefix": prefix_san, "description": pitch, "tags": tags,
            "source": "Built from the Lichess open database (CC0), games of players rated 1600-2200.",
            "lines": lines, "notes": notes}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    for name, color, prefix, pitch, tags in COURSES:
        path = OUT / f"{slug(name)}.json"
        if (only and only not in name.lower()) or (not only and path.exists()):
            continue
        t = time.time()
        for depth in DEPTHS:
            course = build(name, color, prefix, pitch, tags, depth)
            if len(course["lines"]) <= MAX_LINES:
                break
        path.write_text(json.dumps(course, indent=1))
        print(f"{name}: {len(course['lines'])} lines, {round(time.time() - t)} s", flush=True)
    CACHE.write_text(json.dumps(_cache))


if __name__ == "__main__":
    main()
