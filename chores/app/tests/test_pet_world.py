"""Tests for what the pets do with their lives: tricks, trips, friends, growing up.
The AI is faked, as in test_pet_brain.py."""

import asyncio
import json
from datetime import datetime

import pytest

import pet_brain
import pet_world
import pets
from tests.test_pet_brain import ALICE, BOB, NOON, ai, client  # noqa: F401  (fixtures)

TEN = datetime(2026, 12, 20, 10, 0)
TODAY = TEN.date().isoformat()

# One answer that fits every question the pets ask
ANSWER = {
    "personality": "You are brave.", "interests": ["pebbles", "rain"],
    "thought": "Off I go!", "story": "I found a sock city under the bed. A spider waved at me.",
    "keepsake": "a tiny red button", "keepsake_emoji": "🔴",
    "lines": [{"who": "1", "text": "Hello!"}, {"who": "2", "text": "Hi, friend."}],
    "topic": "socks", "learned_1": "Bob's pet loves socks.", "learned_2": "",
    "journal": "I feel taller!", "dream": "I dreamt of a sea of buttons.",
    "reply": "Wheee!", "remember": [], "practise": "none",
}


def _stage(conn, person, xp):
    conn.execute("UPDATE persons SET xp_total = ? WHERE entity_id = ?", (xp, person))
    conn.commit()


def _hatched(conn, *people):
    for person in people:
        pets.mind_row(conn, person)
        conn.execute("UPDATE pet_minds SET personality = 'You are calm.' WHERE person_id = ?", (person,))
    conn.commit()


def _back_home(conn):
    """Moves every trip into the past, as if the pets came back."""
    conn.execute("UPDATE pet_minds SET away_until = datetime('now', '-1 minute')")
    conn.execute("UPDATE pet_journal SET created_at = datetime('now', '-1 minute')")
    conn.execute("UPDATE pet_keepsakes SET found_at = datetime('now', '-1 minute')")
    conn.commit()


def _journal(conn, person=ALICE):
    return [(j["kind"], j["emoji"], j["text"]) for j in pet_world.journal(conn, person)]


# ── Tricks ───────────────────────────────────────────────────────────────────

def test_a_trick_takes_three_practices_at_least_an_hour_apart(client, ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    ai.answer = {**ANSWER, "practise": "spin"}
    for _ in range(2):  # the second one is too soon to count
        client.post(f"/api/pets/{ALICE}/messages", json={"sender": BOB, "text": "spin!"})
    assert [(t["id"], t["progress"], t["learned"]) for t in pet_world.tricks(tmp_db, ALICE)] == [("spin", 1, False)]
    for _ in range(2):
        tmp_db.execute("UPDATE pet_skills SET practised_at = datetime('now', '-2 hours')")
        tmp_db.commit()
        client.post(f"/api/pets/{ALICE}/messages", json={"sender": BOB, "text": "spin!"})
    assert pet_world.tricks(tmp_db, ALICE)[0]["learned"]
    assert _journal(tmp_db) == [("trick", "⭐", "I learned to spin around! Bob taught me.")]
    assert pets.get_pet_view(tmp_db, ALICE)["mind"]["tricks"] == ["spin"]
    # a trick it knows is not practised again
    tmp_db.execute("UPDATE pet_skills SET practised_at = datetime('now', '-2 hours')")
    assert pet_world.practise(tmp_db, ALICE, "spin", "Bob") is None
    assert pet_world.practise(tmp_db, ALICE, "fly", "Bob") is None


def test_an_egg_is_not_taught_tricks(client, ai, tmp_db):
    ai.answer = {**ANSWER, "practise": "spin"}
    client.post(f"/api/pets/{ALICE}/messages", json={"sender": ALICE, "text": "spin!"})
    assert "practise" not in json.dumps(ai.sent[-1]["response_format"])
    assert pet_world.tricks(tmp_db, ALICE) == []


# ── Exploring ────────────────────────────────────────────────────────────────

def test_the_world_opens_up_as_a_pet_grows():
    assert pet_world.places_for("egg") == []
    baby = {p.id for p in pet_world.places_for("baby")}
    assert baby == {"under_bed", "bookshelf", "attic", "kitchen"}
    assert len(pet_world.places_for("teen")) > len(baby)
    assert len(pet_world.places_for("mythic")) == len(pet_world.PLACES)
    assert len({p.emoji for p in pet_world.PLACES}) == len(pet_world.PLACES)


def test_a_trip_shows_once_the_pet_is_back(ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    ai.answer = ANSWER
    asyncio.run(pet_brain.explore(tmp_db, ALICE, TODAY))
    view = pets.get_pet_view(tmp_db, ALICE)["mind"]
    assert view["away"]["place"] in {"under_bed", "bookshelf", "attic", "kitchen"}
    assert view["thought"] == "Off I go!"
    # the story and the keepsake are still on their way
    assert _journal(tmp_db) == [] and pet_world.keepsakes(tmp_db, ALICE) == []

    _back_home(tmp_db)
    assert pets.get_pet_view(tmp_db, ALICE)["mind"]["away"] is None
    assert _journal(tmp_db)[0][2] == ANSWER["story"]
    assert [(k["name"], k["emoji"]) for k in pet_world.keepsakes(tmp_db, ALICE)] == [("a tiny red button", "🔴")]
    assert sum(pet_world.visits(tmp_db, ALICE).values()) == 1


def test_a_keepsake_emoji_must_be_an_emoji(ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    ai.answer = {**ANSWER, "keepsake_emoji": "button"}
    asyncio.run(pet_brain.explore(tmp_db, ALICE, TODAY))
    _back_home(tmp_db)
    assert pet_world.keepsakes(tmp_db, ALICE)[0]["emoji"] == "🎁"
    assert pet_world.emoji("🪨", "🎁") == "🪨" and pet_world.emoji("a 🪨", "🎁") == "🎁"


def test_tick_sends_pets_out_once_a_day_and_lets_them_rest_while_away(ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    ai.answer = ANSWER
    asyncio.run(pet_brain.tick(TEN))
    assert pet_world.away(tmp_db, ALICE) is not None
    assert pet_world.away(tmp_db, BOB) is None  # an egg stays home
    asked = len(ai.sent)
    asyncio.run(pet_brain.tick(TEN))
    assert not any("explore" in json.dumps(s["messages"]) and ALICE in json.dumps(s) for s in ai.sent[asked:])
    _back_home(tmp_db)
    asyncio.run(pet_brain.tick(TEN))
    assert pet_world.away(tmp_db, ALICE) is None  # once a day


# ── Friends ──────────────────────────────────────────────────────────────────

def test_two_pets_talk_and_become_friends(client, ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    _stage(tmp_db, BOB, 300)
    _hatched(tmp_db, ALICE, BOB)
    ai.answer = ANSWER
    asyncio.run(pet_brain.talk(tmp_db, ALICE, BOB, TODAY))
    assert pet_world.friends(tmp_db, ALICE) == {BOB: 10}
    assert pet_world.friends(tmp_db, BOB) == {ALICE: 10}
    talks = client.get("/api/pets/").json()["talks"]
    assert [(line["person_id"], line["text"]) for line in talks[0]["lines"]] == [(ALICE, "Hello!"), (BOB, "Hi, friend.")]
    assert _journal(tmp_db, BOB)[0] == ("friend", "💬", "I talked with Alice's pet about socks.")
    memory = tmp_db.execute("SELECT source, text FROM pet_memories WHERE person_id = ?", (ALICE,)).fetchone()
    assert tuple(memory) == ("Bob's pet", "Bob's pet loves socks.")
    # next time they hear about it, and the closeness shows in their thoughts
    asyncio.run(pet_brain.talk(tmp_db, ALICE, BOB, TODAY))
    assert "Last time they talked about: socks" in ai.prompt
    ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.think(tmp_db, ALICE, NOON))
    assert "Bob's pet, Bob's axolotl, a friend." in ai.prompt


def test_a_one_sided_conversation_is_not_kept(ai, tmp_db):
    _hatched(tmp_db, ALICE, BOB)
    ai.answer = {**ANSWER, "lines": [{"who": "1", "text": "Hello?"}, {"who": "1", "text": "Anyone?"}]}
    with pytest.raises(pet_brain.AiUnavailable):
        asyncio.run(pet_brain.talk(tmp_db, ALICE, BOB, TODAY))
    assert pet_world.friends(tmp_db, ALICE) == {} and pet_world.recent_talks(tmp_db) == []


def test_tick_has_two_pets_at_home_talk(ai, tmp_db, monkeypatch):
    for person in (ALICE, BOB):
        _stage(tmp_db, person, 300)
    _hatched(tmp_db, ALICE, BOB)
    tmp_db.execute("UPDATE pet_minds SET explored_on = ?", (TODAY,))  # no trips today
    tmp_db.commit()
    ai.answer = ANSWER
    asyncio.run(pet_brain.tick(TEN))
    assert len(pet_world.recent_talks(tmp_db)) == 1
    asyncio.run(pet_brain.tick(TEN))
    assert len(pet_world.recent_talks(tmp_db)) == 1  # once a day


# ── Growing up ───────────────────────────────────────────────────────────────

def test_a_pet_looks_back_when_it_grows_up(ai, tmp_db):
    _hatched(tmp_db, ALICE, BOB)
    ai.answer = ANSWER
    asyncio.run(pet_brain.tick(datetime(2026, 12, 20, 23, 0)))  # first seen: nothing to celebrate
    assert pets.mind_row(tmp_db, ALICE)["grown_stage"] == "egg" and len(ai.sent) == 0

    _stage(tmp_db, ALICE, 900)
    asyncio.run(pet_brain.tick(datetime(2026, 12, 20, 23, 0)))
    mind = pets.mind_row(tmp_db, ALICE)
    assert (mind["grown_stage"], mind["personality"]) == ("teen", "You are brave.")
    assert _journal(tmp_db) == [("grow", "🌱", "I feel taller!")]
    assert "You are a teenager" in ai.prompt

    _stage(tmp_db, ALICE, 300)  # a chore undone: no growing down
    asked = len(ai.sent)
    asyncio.run(pet_brain.tick(datetime(2026, 12, 20, 23, 0)))
    assert len(ai.sent) == asked and pets.mind_row(tmp_db, ALICE)["grown_stage"] == "baby"


def test_dreams_go_in_the_journal(ai, tmp_db):
    _hatched(tmp_db, ALICE)
    ai.answer = {**ANSWER, "forget": []}
    asyncio.run(pet_brain.reflect(tmp_db, ALICE, TODAY))
    assert _journal(tmp_db) == [("dream", "💤", "I dreamt of a sea of buttons.")]


def test_a_pet_knows_its_own_life(ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    for _ in range(3):
        pet_world.practise(tmp_db, ALICE, "bow", "Bob")
        tmp_db.execute("UPDATE pet_skills SET practised_at = datetime('now', '-2 hours')")
    pet_world.practise(tmp_db, ALICE, "jump", "Bob")
    ai.answer = ANSWER
    asyncio.run(pet_brain.explore(tmp_db, ALICE, TODAY))
    _back_home(tmp_db)
    ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.think(tmp_db, ALICE, NOON))
    prompt = ai.prompt
    assert "Tricks you can do: take a bow." in prompt
    assert "Tricks you are learning: jump high (1 of 3 practices)." in prompt
    assert "Keepsakes on your shelf: a tiny red button." in prompt
    assert ANSWER["story"] in prompt and "I learned to take a bow!" in prompt
    assert "You are a baby" in prompt


def test_journal_page(client, ai, tmp_db):
    _stage(tmp_db, ALICE, 300)
    ai.answer = ANSWER
    asyncio.run(pet_brain.explore(tmp_db, ALICE, TODAY))
    _back_home(tmp_db)
    page = client.get(f"/api/pets/{ALICE}/journal").json()
    assert page["journal"][0]["kind"] == "explore"
    assert page["can_learn"] and set(page["all_tricks"]) == set(pet_world.TRICKS)
    assert len(page["places"]) == 4 and sum(p["visits"] for p in page["places"]) == 1
    assert page["places_total"] == len(pet_world.PLACES)
    assert client.get("/api/pets/person.nobody/journal").status_code == 404
