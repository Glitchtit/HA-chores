"""A culture the pets share (pet_culture.py): rituals, in-jokes, nicknames."""

import pet_culture as pc
import pet_world
from tests.test_pets import _seed_person

ALICE, BOB, CAROL = "person.alice", "person.bob", "person.carol"
NAMES = {ALICE: "Ree", BOB: "Glitch"}


def _people(conn):
    _seed_person(conn, ALICE, "Alice")
    _seed_person(conn, BOB, "Bob")
    _seed_person(conn, CAROL, "Carol")


def test_a_joke_is_shared_by_both(tmp_db):
    _people(tmp_db)
    assert pc.coin(tmp_db, ALICE, BOB, {"kind": "joke", "text": "the sock that got away"}, NAMES)
    for pet, other in ((ALICE, "Glitch"), (BOB, "Ree")):
        [item] = pc.of_pet(tmp_db, pet)
        assert (item["kind"], item["text"]) == ("joke", "the sock that got away")
        assert pet_world.journal(tmp_db, pet)[0]["text"] == f"{other} and I have a new in-joke: the sock that got away."


def test_a_nickname_is_for_a_person(tmp_db):
    _people(tmp_db)
    assert pc.coin(tmp_db, ALICE, BOB, {"kind": "nickname", "text": "the factory builder", "about": "Bob"}, NAMES)
    assert pc.of_pet(tmp_db, ALICE)[0]["about"] == "Bob"
    assert not pc.coin(tmp_db, ALICE, BOB, {"kind": "nickname", "text": "x", "about": "Zed"}, NAMES)


def test_a_ritual_needs_a_place_moves_and_an_hour(tmp_db):
    _people(tmp_db)
    ritual = {"kind": "ritual", "text": "watch the snow at dusk", "place": "window",
              "moves": ["sit", "watch"], "hour": 16}
    assert pc.coin(tmp_db, ALICE, BOB, ritual, NAMES)
    assert [(r["a"], r["b"], r["place"], r["moves"], r["hour"]) for r in pc.rituals(tmp_db)] == \
        [(ALICE, BOB, "window", ["sit", "watch"], 16)]
    for bad in ({"place": "roof"}, {"moves": ["fly"]}, {"moves": []}, {"hour": 3}, {"hour": "16"}):
        assert not pc.coin(tmp_db, ALICE, BOB, {**ritual, **bad}, NAMES), bad


def test_rejects_empty_unknown_and_unsafe(tmp_db):
    _people(tmp_db)
    for bad in ({"kind": "joke", "text": ""}, {"kind": "song", "text": "la"}, {"kind": "joke", "text": "knife fight"},
                {"kind": "joke", "text": "see www.x.y"}, None, "joke"):
        assert not pc.coin(tmp_db, ALICE, BOB, bad, NAMES), bad


def test_six_per_pair(tmp_db):
    _people(tmp_db)
    for n in range(8):
        pc.coin(tmp_db, ALICE, BOB, {"kind": "joke", "text": f"joke {n}"}, NAMES)
    pc.coin(tmp_db, ALICE, CAROL, {"kind": "joke", "text": "other pair"}, NAMES)
    texts = [c["text"] for c in pc.of_pet(tmp_db, ALICE)]
    assert len(texts) == 7 and "joke 0" not in texts and "other pair" in texts


def test_situation_lines(tmp_db):
    _people(tmp_db)
    pc.coin(tmp_db, ALICE, BOB, {"kind": "joke", "text": "the sock that got away"}, NAMES)
    pc.coin(tmp_db, ALICE, BOB, {"kind": "nickname", "text": "the factory builder", "about": "Bob"}, NAMES)
    pc.coin(tmp_db, BOB, ALICE, {"kind": "ritual", "text": "watch the snow at dusk", "place": "window",
                                 "moves": ["watch"], "hour": 16}, NAMES)
    assert pc.situation(tmp_db, ALICE, NAMES) == [
        "With Glitch you share: an in-joke about the sock that got away; you call Bob 'the factory builder';"
        " a ritual: watch the snow at dusk (at 16:00)."]


def test_rituals_only_while_pets_are_surely_awake(tmp_db):
    _people(tmp_db)
    ritual = {"kind": "ritual", "text": "stretch", "place": "rug", "moves": ["stretch"]}
    assert not pc.coin(tmp_db, ALICE, BOB, {**ritual, "hour": 8}, NAMES)
    assert not pc.coin(tmp_db, ALICE, BOB, {**ritual, "hour": 21}, NAMES)
    assert pc.coin(tmp_db, ALICE, BOB, {**ritual, "hour": 9}, NAMES)
    assert pc.coin(tmp_db, ALICE, BOB, {**ritual, "hour": 20, "text": "late stretch"}, NAMES)


def test_a_nickname_matches_the_name_in_any_case(tmp_db):
    _people(tmp_db)
    assert pc.coin(tmp_db, ALICE, BOB, {"kind": "nickname", "text": "Big Feet", "about": "bob"}, NAMES)
    assert pc.of_pet(tmp_db, ALICE)[0]["about"] == "Bob"


def test_nickname_for_a_non_ascii_name_in_lower_case(tmp_db):
    _people(tmp_db)
    _seed_person(tmp_db, "person.dave", "Äiti")
    assert pc.coin(tmp_db, ALICE, BOB, {"kind": "nickname", "text": "the boss", "about": "äiti"}, NAMES)
    assert pc.of_pet(tmp_db, ALICE)[0]["about"] == "Äiti"
