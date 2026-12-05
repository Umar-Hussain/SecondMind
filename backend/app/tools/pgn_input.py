"""Turning whatever a user pastes or uploads into something the importer can read.

Real files are messy: a Lichess study export contains the words ``lichess.org/study/`` in its
header (so it must never be mistaken for a link), Notepad saves a hidden byte-order mark, move
lists carry ``!`` and ``?`` marks, figurine symbols or ``0-0`` for castling, and people paste a
study link instead of a file. Everything here is decided on the server so the web form, the
upload route and scripts all behave the same.
"""

from __future__ import annotations

import re

import chess
import httpx
from fastapi import HTTPException

from app.tools.http import NotFoundError, RateLimitedError

MAX_CHARS = 8_000_000  # about 8 MB of text: far more than any repertoire

_FIGURINE = {"♔": "K", "♕": "Q", "♖": "R", "♗": "B", "♘": "N",
             "♚": "K", "♛": "Q", "♜": "R", "♝": "B", "♞": "N"}
# a single Lichess study address and nothing else
_STUDY_ONLY = re.compile(r"^(https?://)?(www\.)?lichess\.org/study/[A-Za-z0-9/_\-.?=&#%]+$", re.I)


def clean_text(text: str) -> str:
    """Remove the hidden byte-order mark, normalise line ends, turn figurine pieces into letters."""
    text = text.replace("﻿", "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    for fig, letter in _FIGURINE.items():
        text = text.replace(fig, letter)
    return text.strip()


def split_input(pgn: str | None, moves_text: str | None, study_url: str | None) -> tuple[str | None, str | None]:
    """Return (pgn_text, study_url): exactly one of them is set, or both are None for empty input.

    A study link is recognised only when the whole text IS a link; a PGN that merely mentions one
    (every Lichess study export does) stays a PGN.
    """
    raw = clean_text(pgn or moves_text or "")
    if len(raw) > MAX_CHARS:
        raise HTTPException(413, "That file is too large (over 8 MB). A repertoire file is normally a few hundred kilobytes. "
                                 "Split it into smaller files and import them one by one.")
    if raw and "\n" not in raw and _STUDY_ONLY.match(raw):
        return None, raw
    if raw:
        return raw, None
    if study_url and study_url.strip():
        return None, study_url.strip()
    return None, None


def study_text(study_url: str) -> str:
    """Download a Lichess study as PGN, turning every failure into a message a player can act on."""
    from app.tools.lichess import export_study_pgn

    hint = " You can also open the study on Lichess, choose Share, then Download PGN, and upload that file here."
    try:
        return export_study_pgn(study_url)
    except NotFoundError as exc:
        raise HTTPException(422, "Lichess could not find that study. Check the link." + hint) from exc
    except RateLimitedError as exc:
        raise HTTPException(429, "Lichess is asking us to slow down. Try again in a minute." + hint) from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            raise HTTPException(422, "Lichess did not let us read that study: it is private or unlisted." + hint) from exc
        raise HTTPException(502, f"Lichess answered with an error ({exc.response.status_code})." + hint) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Could not reach Lichess. Check your internet connection." + hint) from exc


def friendly_issue(message: str) -> str:
    """Plain-language version of an import problem."""
    m = re.match(r"illegal move '(.+)'", message)
    if m:
        return f"'{m.group(1)}' is not a legal move at that point, so the line stops there."
    return message


def default_name(moves_uci: list[str], color: str) -> str:
    """A name for a repertoire that has none: the opening its main line reaches."""
    from app.tools.openings import classify

    info = classify(moves_uci)
    if info.name and info.name != "Unknown Opening":
        return info.name.split(":")[0].strip() + f" ({color.capitalize()})"
    return f"{color.capitalize()} repertoire"


def main_line(tree) -> list[str]:
    """The first move at every position of the tree, from the start (UCI)."""
    board, out = chess.Board(), []
    for _ in range(40):
        from app.tools.pgn_utils import fen_key

        node = tree.nodes.get(fen_key(board))
        if node is None:
            break
        move = node.user_move if board.turn == tree.user_turn else (node.opponent_moves[0] if node.opponent_moves else None)
        move = move or (node.user_moves() or node.opponent_moves or [None])[0]
        if not move:
            break
        try:
            board.push_uci(move)
        except ValueError:
            break
        out.append(move)
    return out
