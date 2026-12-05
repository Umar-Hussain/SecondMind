"""Importing a repertoire from real-world input: every way a user can paste or upload one."""

import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.tools import pgn_input
from app.tools.http import NotFoundError

STUDY_PGN = (
    '[Event "Caro-Kann: Advance"]\n[Site "https://lichess.org/study/abcd1234/xyz"]\n[Result "*"]\n[Variant "Standard"]\n'
    '[Orientation "black"]\n\n1. e4 { [%clk 0:03:00] } c6 { [%eval 0.2] [%cal Gc6d5] } 2. d4 d5 3. e5 ( 3. exd5 cxd5 4. c4 ) '
    '3... Bf5 { [%csl Gf5] A main move. } 4. Nf3 e6 *\n')


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def headers(api):
    tok = api.post("/auth/signup", json={"username": "imp_" + secrets.token_hex(3), "password": "a-long-password"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def _post(api, headers, text, color="auto", key="pgn", **extra):
    return api.post("/repertoires", json={key: text, "color": color, **extra}, headers=headers)


def test_lichess_study_export_is_a_pgn_not_a_link(api, headers, monkeypatch) -> None:
    """Every study export mentions lichess.org/study/ in its header: it must not be downloaded again."""
    def boom(url):
        raise AssertionError("a PGN must never be fetched as a study link")
    monkeypatch.setattr("app.tools.lichess.export_study_pgn", boom)
    res = _post(api, headers, STUDY_PGN).json()
    assert res["saved"] and res["color"] == "black" and res["name"] == "Caro-Kann"


def test_hidden_bom_and_windows_line_ends(api, headers) -> None:
    text = "﻿[Event \"x\"]\r\n[Orientation \"white\"]\r\n\r\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *\r\n"
    assert _post(api, headers, text).json()["saved"]


@pytest.mark.parametrize("moves", [
    "1. e4 c6\n2. d4 d5\n3. e5! Bf5?!",                       # ! and ? marks, line breaks
    "1. e4 $1 c6 $14 2. d4 d5 1/2-1/2",                        # NAG codes and a result
    "1.e4 {king pawn} c6 2.d4 d5",                             # comments
    "1. e4 c6 2. d4 d5 3. e5 Bf5 4. h4 h5",                    # plain
    "1. ♙e4 c6",                                          # figurine pawn is ignored safely
])
def test_plain_move_lists_save_once_a_side_is_chosen(api, headers, moves) -> None:
    first = _post(api, headers, moves, key="moves_text").json()
    assert first["saved"] is False and first["needs_color"] is True  # a list cannot say which side it is for
    assert "Which side do you play" in first["issues"][0]["message"]
    again = _post(api, headers, moves, color="black", key="moves_text").json()
    assert again["saved"] and again["color"] == "black"


def test_figurine_pieces_are_read(api, headers) -> None:
    res = _post(api, headers, "1. e4 e5 2. ♘f3 ♘c6", color="white", key="moves_text").json()
    assert res["saved"] and res["nodes"] == 5


def test_nothing_to_import_is_explained(api, headers) -> None:
    for text in ('[Event "Empty"]\n[Result "*"]\n\n*\n', "hello this is not chess"):
        res = _post(api, headers, text).json()
        assert res["saved"] is False and not res.get("needs_color")
        assert "No chess moves" in res["issues"][0]["message"] or "legal move" in res["issues"][0]["message"]


def test_name_comes_from_the_opening_when_the_file_has_none(api, headers) -> None:
    res = _post(api, headers, "1.e4 c6 2.d4 d5 3.e5", color="black", key="moves_text").json()
    assert res["name"].startswith("Caro-Kann")


def test_illegal_move_is_reported_in_plain_words(api, headers) -> None:
    res = _post(api, headers, "1.e4 e5 2.Nf6 Nc6", color="white", key="moves_text").json()
    assert res["saved"] and "not a legal move" in res["issues"][0]["message"]


@pytest.mark.parametrize("error, status, words", [
    (httpx.HTTPStatusError("x", request=httpx.Request("GET", "http://x"), response=httpx.Response(403)), 422, "private"),
    (NotFoundError("x"), 422, "could not find"),
    (httpx.ConnectError("offline"), 502, "Could not reach Lichess"),
])
def test_study_link_errors_are_friendly(api, headers, monkeypatch, error, status, words) -> None:
    def fail(url):
        raise error
    monkeypatch.setattr("app.tools.lichess.export_study_pgn", fail)
    res = _post(api, headers, "https://lichess.org/study/abcd1234", key="study_url")
    assert res.status_code == status and words in res.json()["detail"]
    assert "Download PGN" in res.json()["detail"]  # and tells the user what to do instead


def test_link_pasted_in_the_text_box_is_recognised(api, headers, monkeypatch) -> None:
    seen = {}
    monkeypatch.setattr("app.tools.lichess.export_study_pgn", lambda url: seen.setdefault("url", url) and STUDY_PGN)
    res = _post(api, headers, "  https://lichess.org/study/abcd1234  ", key="moves_text").json()
    assert res["saved"] and seen["url"].endswith("abcd1234")


def test_oversized_text_is_refused_politely(api, headers) -> None:
    res = _post(api, headers, "1.e4 " * 2_000_000)
    assert res.status_code == 413 and "too large" in res.json()["detail"]


def test_clean_text_helper() -> None:
    assert pgn_input.clean_text("﻿a\r\nb") == "a\nb"
