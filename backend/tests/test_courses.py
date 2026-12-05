"""Opening courses: lines of a repertoire, the stocked library and learned-line tracking."""

import secrets

import pytest
from fastapi.testclient import TestClient

from app.config import FIXTURES_DIR
from app.main import app
from app.tools.library_seed import COURSES, build_course_tree
from app.tools.repertoire import import_pgn, lines


def test_lines_are_paths_to_leaves() -> None:
    tree = import_pgn((FIXTURES_DIR / "repertoire_black.pgn").read_text(), "black", "Caro")
    out = lines(tree, detail=True)
    assert out and all(len(set(l["id"] for l in out)) == len(out) for _ in [0])  # ids are unique
    first = out[0]
    assert first["san"][0] == "e4" and first["plies"] == len(first["uci"]) == len(first["san"])
    assert first["label"]  # the opening name reached by the line
    assert all(l["uci"] != out[0]["uci"] for l in out[1:])  # no duplicate lines


def test_course_tree_follows_the_prefix_and_the_main_line() -> None:
    tree = build_course_tree("Caro-Kann Defence", "black", "e4 c6")
    ln = lines(tree, detail=True)
    assert 1 <= len(ln) <= 60
    assert all(l["san"][:2] == ["e4", "c6"] for l in ln)  # every line starts with the course moves
    # the player (Black) has exactly one move at every position: the main line
    for node in tree.nodes.values():
        assert len(node.user_moves()) <= 1


def test_all_listed_courses_build() -> None:
    for name, color, prefix, pitch, tags in COURSES:
        assert pitch and tags
        tree = build_course_tree(name, color, prefix, 1)
        assert tree.nodes, name


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:  # starting the app stocks the library
        yield c


def test_library_is_stocked_and_progress_is_tracked(api) -> None:
    name = "course_" + secrets.token_hex(3)
    tok = api.post("/auth/signup", json={"username": name, "password": "a-long-password"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    library = api.get("/library", headers=h).json()
    assert len(library) >= len(COURSES)
    course = next(r for r in library if r["name"] == "Caro-Kann Defence")
    assert course["tags"] and course["lines_total"] > 0 and course["lines_learned"] == 0

    data = api.get(f"/repertoires/{course['id']}/lines", headers=h).json()
    assert data["total"] == course["lines_total"] and data["learned"] == 0
    first = data["lines"][0]
    res = api.post(f"/repertoires/{course['id']}/lines/{first['id']}", json={"learned": True, "mistakes": 2}, headers=h).json()
    assert res["learned"] and res["attempts"] == 1 and res["lines_learned"] == 1

    again = api.get(f"/repertoires/{course['id']}/lines", headers=h).json()
    assert again["learned"] == 1 and again["lines"][0]["mistakes"] == 2
    # learned lines stay learned even if a later attempt is not marked
    api.post(f"/repertoires/{course['id']}/lines/{first['id']}", json={"learned": False, "mistakes": 1}, headers=h)
    assert api.get(f"/repertoires/{course['id']}/lines", headers=h).json()["learned"] == 1
    # progress is per user
    other = api.post("/auth/signup", json={"username": "o_" + secrets.token_hex(3), "password": "a-long-password"}).json()["token"]
    assert api.get(f"/repertoires/{course['id']}/lines", headers={"Authorization": f"Bearer {other}"}).json()["learned"] == 0
    assert api.get("/progress/lines", headers=h).json()["lines_learned"] == 1


def test_course_files_build_trees() -> None:
    """Courses built from the Lichess database load into valid, credited trees."""
    import json

    from app.tools.library_seed import COURSE_FILES, tree_from_course_file

    files = [p for p in COURSE_FILES.glob("*.json") if not p.name.startswith("_")]
    assert len(files) >= 20
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        tree = tree_from_course_file(data)
        found = lines(tree)
        assert 1 <= len(found) <= 60, path.name
        assert all(len(node.user_moves()) <= 1 for node in tree.nodes.values()), path.name  # one player move per position
        assert all(line["uci"][0] == data["lines"][0][0] for line in found), path.name
        assert "CC0" in data["source"]


def test_library_holds_all_courses(api) -> None:
    tok = api.post("/auth/signup", json={"username": "lib_" + secrets.token_hex(3), "password": "a-long-password"}).json()["token"]
    names = {r["name"] for r in api.get("/library", headers={"Authorization": f"Bearer {tok}"}).json()}
    assert len(names) >= 47 and {"Smith-Morra Gambit", "Sicilian Dragon", "Caro-Kann Defence"} <= names


def test_weak_spots_show_the_moves_so_far_and_what_the_repertoire_plays(api, require_engine) -> None:
    """Each saved weak spot carries the real game moves leading to it and the repertoire's own move."""
    from pathlib import Path

    from app.config import FIXTURES_DIR
    from app.db import SessionLocal
    from app.models import User
    from app.services import analysis_jobs
    from sqlalchemy import select

    name = "ctx_" + secrets.token_hex(3)
    tok = api.post("/auth/signup", json={"username": name, "password": "a-long-password"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    api.patch("/auth/me", json={"lichess_username": "demo_player"}, headers=h)
    pgn = (FIXTURES_DIR / "repertoire_white.pgn").read_text()
    assert api.post("/repertoires", json={"name": "e4", "color": "white", "pgn": pgn}, headers=h).json()["saved"]
    assert api.post("/analyze?depth=8", json={"max_games": 60}, headers=h).status_code == 200
    with SessionLocal() as s:
        uid = s.scalars(select(User.id).where(User.username == name)).one()
        analysis_jobs.build_and_save_report(s, uid)
    items = api.get("/report/saved", headers=h).json()["report"]["leaks"]
    ruy = next(i for i in items if i["played_san"] == "Nxe5")
    assert ruy["line"].startswith("1.e4 e5 2.Nf3 Nc6 3.")  # the real game moves up to the mistake
    assert ruy["line"].split()[-1] != "Nxe5"  # the line ends before the move that was played
    with_rep = [i for i in items if i["repertoire_moves"]]
    assert with_rep and with_rep[0]["repertoire_moves"][0]["moves"]
