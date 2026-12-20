"""Wishes the pets make, and how they leave the house (pet_wishes.py)."""

import json

import pet_wishes as pw
import pet_world
from tests.test_pets import _seed_person

ALICE, BOB = "person.alice", "person.bob"


def _people(conn):
    _seed_person(conn, ALICE, "Alice")
    _seed_person(conn, BOB, "Bob")
    conn.execute("UPDATE pet_states SET pet_name = 'Ree' WHERE person_id = ?", (ALICE,))
    conn.commit()


def _status(conn, wish_id):
    return conn.execute("SELECT status FROM pet_wishes WHERE id = ?", (wish_id,)).fetchone()[0]


def _set(conn, wish_id, **values):
    for column, value in values.items():
        conn.execute(f"UPDATE pet_wishes SET {column} = {value} WHERE id = ?", (wish_id,))
    conn.commit()


def _journal(conn, person=ALICE):
    return [(j["kind"], j["emoji"], j["text"]) for j in pet_world.journal(conn, person)]


def test_scrub_removes_names_and_links(tmp_db):
    _people(tmp_db)
    assert pw.scrub(tmp_db, "REE wants alice to see https://x.y/z now") == "a pet wants someone to see now"
    assert pw.scrub(tmp_db, "Bobcats are fine, Bob's are not") == "Bobcats are fine, someone's are not"
    assert len(pw.scrub(tmp_db, "w" * 500)) == pw.WISH_CHARS


def test_same_wish_raises_pressure(tmp_db):
    _people(tmp_db)
    first = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    assert pw.add_wish(tmp_db, BOB, "paint the glass", True, first) == first
    assert pw.add_wish(tmp_db, BOB, "paint the glass", True, first) == first
    wish = pw.open_wishes(tmp_db)[0]
    assert (wish["count"], wish["pets"], wish["pressure"]) == (3, [ALICE, BOB], 4)
    assert len(pw.open_wishes(tmp_db, ALICE)) == 1
    # same_as an id that isn't open makes a new wish
    assert pw.add_wish(tmp_db, BOB, "fly", True, 999) != first


def test_unbuildable_is_a_dream(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "a new hat drawn for me", False, None)
    _set(tmp_db, wish, count=5)
    assert _status(tmp_db, wish) == "dream"
    assert pw.make_ready(tmp_db) is None


def test_make_ready_once_a_week(tmp_db):
    _people(tmp_db)
    strong = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    pw.add_wish(tmp_db, BOB, "draw", True, strong)
    weak = pw.add_wish(tmp_db, BOB, "build a fort", True, None)
    _set(tmp_db, weak, count=2)
    assert pw.make_ready(tmp_db) == strong
    assert _journal(tmp_db)[0] == ("wish", "🌠", "I made a wish: draw on the window")
    assert _journal(tmp_db, BOB)[0][2] == "I made a wish: draw on the window"
    assert pw.make_ready(tmp_db) is None
    _set(tmp_db, strong, ready_at="datetime('now', '-8 days')")
    assert pw.make_ready(tmp_db) == weak


def test_a_lonely_wish_is_not_sent(tmp_db):
    _people(tmp_db)
    pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    assert pw.make_ready(tmp_db) is None


def test_veto_only_while_ready(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    assert not pw.veto(tmp_db, wish)  # still open
    _set(tmp_db, wish, status="'ready'", ready_at="CURRENT_TIMESTAMP")
    assert pw.veto(tmp_db, wish) and _status(tmp_db, wish) == "dropped"
    other = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, other, status="'filed'")
    assert not pw.veto(tmp_db, other) and _status(tmp_db, other) == "filed"


def test_due_after_24_hours(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, status="'ready'", ready_at="CURRENT_TIMESTAMP")
    assert pw.due(tmp_db) == []
    _set(tmp_db, wish, ready_at="datetime('now', '-25 hours')")
    assert [w["id"] for w in pw.due(tmp_db)] == [wish]


def test_sync_shipped(tmp_db, tmp_path):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    _set(tmp_db, wish, status="'filed'")
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped": [wish, 99]}))
    pw.sync_shipped(tmp_db, shipped)
    pw.sync_shipped(tmp_db, shipped)
    assert _status(tmp_db, wish) == "shipped"
    assert [j for j in _journal(tmp_db) if j[1] == "✨"] == [("wish", "✨", "My wish came true: draw on the window")]
    pw.sync_shipped(tmp_db, tmp_path / "missing.json")  # no file: nothing happens


def test_expire_after_14_days(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, status="'filed'", count=4, filed_at="datetime('now', '-15 days')")
    young = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, young, status="'filed'", filed_at="datetime('now', '-2 days')")
    pw.expire(tmp_db)
    assert _status(tmp_db, wish) == "open" and _status(tmp_db, young) == "filed"
    assert tmp_db.execute("SELECT count FROM pet_wishes WHERE id = ?", (wish,)).fetchone()[0] == 2


def test_wishes_of(tmp_db):
    _people(tmp_db)
    kept = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    gone = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, gone, status="'dropped'")
    assert [(w["id"], w["status"]) for w in pw.wishes_of(tmp_db, ALICE)] == [(kept, "open")]
    assert pw.wishes_of(tmp_db, BOB) == []
