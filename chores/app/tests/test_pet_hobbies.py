"""Hobbies the pets take up, and the things they keep (pet_hobbies.py). No AI."""

import pet_hobbies as ph
import pet_world
from tests.test_pets import _seed_person

ALICE = "person.alice"
PAINTING = {"name": "Painting", "emoji": "🎨", "place": "window",
            "moves": ["sit", "watch", "scratch"], "line": "I painted the rain."}
SHELF_SONG = {"name": "Shelf song", "emoji": "🎶", "place": "shelf",
              "moves": ["climb", "sing"], "line": "We sang by the jar."}


def _hobby(**changes):
    return ph.check_hobby({**PAINTING, **changes}, ["Alice"])


def _journal(conn):
    return [(j["kind"], j["text"]) for j in pet_world.journal(conn, ALICE)]


def _age(conn, hours, column="done_at"):
    conn.execute(f"UPDATE pet_hobbies SET {column} = datetime('now', '-{hours} hours')")
    conn.commit()


def test_check_hobby_keeps_a_good_one():
    assert _hobby() == {**PAINTING, "id": "painting"}


def test_check_hobby_keeps_a_hobby_on_the_shelf():
    assert ph.check_hobby(SHELF_SONG, []) == {**SHELF_SONG, "id": "shelf_song"}


def test_check_hobby_rejects():
    for bad in ({"moves": ["sit", "fly"]}, {"place": "roof"}, {"moves": []},
                {"moves": ["sit"] * 5}, {"name": "Alice's game"}, {"line": "see http://x.y"},
                {"line": "I like www.x.y"}, {"name": "Knife fight"}, {"name": ""}):
        assert _hobby(**bad) is None, bad
    assert ph.check_hobby("painting", []) is None
    assert _hobby(name="A" * 40)["name"] == "A" * 30
    assert _hobby(emoji="paint")["emoji"] == "✨"


def test_ninth_hobby_drops_the_weakest(tmp_db):
    _seed_person(tmp_db)
    for n in range(1, 10):
        assert ph.add_hobby(tmp_db, ALICE, _hobby(name=f"Game {n}"), "chat", n * 10)
    names = [h["name"] for h in ph.hobbies(tmp_db, ALICE)]
    assert len(names) == 8 and "Game 1" not in names and names[0] == "Game 9"
    assert ("hobby", "New hobby: game 9.") in _journal(tmp_db)


def test_taught_hobby_journal(tmp_db):
    _seed_person(tmp_db)
    assert ph.add_hobby(tmp_db, ALICE, _hobby(), "Glitch", ph.TAUGHT_STRENGTH)
    assert not ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", 40)
    assert _journal(tmp_db) == [("hobby", "Glitch taught me a new hobby: painting.")]
    hobby = ph.hobbies(tmp_db, ALICE)[0]
    assert (hobby["strength"], hobby["origin"], hobby["moves"]) == (20, "Glitch", ["sit", "watch", "scratch"])


def test_doing_counts_once_an_hour(tmp_db):
    _seed_person(tmp_db)
    ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", ph.START_STRENGTH)
    assert ph.did_hobby(tmp_db, ALICE, "painting")
    assert not ph.did_hobby(tmp_db, ALICE, "painting")
    assert ph.hobbies(tmp_db, ALICE)[0]["strength"] == 45
    _age(tmp_db, 2)
    assert ph.did_hobby(tmp_db, ALICE, "painting")
    assert ph.hobbies(tmp_db, ALICE)[0]["strength"] == 50
    assert not ph.did_hobby(tmp_db, ALICE, "chess")


def test_strength_stays_within_100(tmp_db):
    _seed_person(tmp_db)
    ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", 95)
    ph.mentioned(tmp_db, ALICE, "painting")
    assert ph.hobbies(tmp_db, ALICE)[0]["strength"] == 100


def test_fade_and_forget(tmp_db):
    _seed_person(tmp_db)
    ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", 3)
    ph.add_hobby(tmp_db, ALICE, _hobby(name="Singing"), "chat", 40)
    _age(tmp_db, 30, "created_at")
    ph.mentioned(tmp_db, ALICE, "singing")  # 55, talked about today
    ph.fade(tmp_db, ALICE)
    assert [(h["id"], h["strength"]) for h in ph.hobbies(tmp_db, ALICE)] == [("singing", 55)]
    assert _journal(tmp_db)[0] == ("hobby", "I don't do much painting any more.")


def test_a_new_hobby_does_not_fade_on_its_first_night(tmp_db):
    _seed_person(tmp_db)
    ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", 40)
    ph.fade(tmp_db, ALICE)
    assert ph.hobbies(tmp_db, ALICE)[0]["strength"] == 40


def test_things_roundtrip(tmp_db):
    _seed_person(tmp_db)
    assert ph.get_thing(tmp_db, ALICE, "drawing", "window") is None
    ph.put_thing(tmp_db, ALICE, "drawing", "window", {"colors": 3})
    ph.put_thing(tmp_db, ALICE, "drawing", "window", {"colors": 4})
    ph.put_thing(tmp_db, ALICE, "drawing", "door", [1])
    assert ph.get_thing(tmp_db, ALICE, "drawing", "window") == {"colors": 4}
    assert ph.things(tmp_db, ALICE, "drawing") == {"window": {"colors": 4}, "door": [1]}


def test_household_names(tmp_db):
    _seed_person(tmp_db)
    tmp_db.execute("UPDATE pet_states SET pet_name = 'Ree' WHERE person_id = ?", (ALICE,))
    assert sorted(ph.household_names(tmp_db)) == ["Alice", "Ree"]


# ── Endpoints ────────────────────────────────────────────────────────────────

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from tests.test_pet_brain import ai, client  # noqa: E402,F401  (fixtures)


def test_hobby_done_endpoint(client, tmp_db):
    ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", 40)
    url = f"/api/pets/{ALICE}/hobbies/painting/done"
    assert client.post(url).json() == {"counted": True}
    assert client.post(url).json() == {"counted": False}
    assert client.post(f"/api/pets/{ALICE}/hobbies/chess/done").status_code == 404


def test_household_view_and_journal_have_hobbies(client, tmp_db):
    ph.add_hobby(tmp_db, ALICE, _hobby(), "chat", 40)
    mine = next(p for p in client.get("/api/pets/").json()["pets"] if p["person_id"] == ALICE)
    assert mine["mind"]["hobbies"] == [{"id": "painting", "name": "Painting", "emoji": "🎨",
                                        "place": "window", "moves": ["sit", "watch", "scratch"],
                                        "line": "I painted the rain.", "strength": 40}]
    page = client.get(f"/api/pets/{ALICE}/journal").json()
    assert page["hobbies"][0]["origin"] == "chat" and page["wishes"] == []


def test_pet_routers_are_mounted(tmp_path):
    import main
    (tmp_path / "pet_probe.py").write_text(
        "from fastapi import APIRouter\nrouter = APIRouter()\n"
        "@router.get('/api/pets/probe')\ndef probe():\n    return {'ok': True}\n")
    (tmp_path / "pets.py").write_text("raise RuntimeError('not a pet ability')\n")
    (tmp_path / "pet_empty.py").write_text("x = 1\n")
    app = FastAPI()
    assert main.mount_pet_routers(app, tmp_path) == ["pet_probe"]
    assert TestClient(app).get("/api/pets/probe").json() == {"ok": True}


def test_check_hobby_ignores_one_letter_names():
    assert ph.check_hobby({**PAINTING, "line": "I painted a cloud."}, ["A", "I"])["line"] == "I painted a cloud."
