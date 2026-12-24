"""The inner life in the AI steps: feelings, senses, follow-ups, projects,
beliefs, looking back, culture. The AI is faked, as in test_pet_brain.py."""

import asyncio
import json
from datetime import date, datetime, timedelta

import pet_brain
import pet_culture as pc
import pet_feelings as pf
import pet_self as me
import pet_senses as ps
import pet_world
import pets
from tests.test_pet_brain import ALICE, BOB, NOON, ai, client  # noqa: F401  (fixtures)

TODAY = "2026-12-20"  # NOON's date
SUNDAY_NIGHT = datetime(2026, 12, 20, 3, 0)  # 2026-12-20 is a Sunday
MONDAY_NIGHT = datetime(2026, 12, 21, 3, 0)


def _grown(conn, *people):
    for person in people:
        conn.execute("UPDATE persons SET xp_total = 300 WHERE entity_id = ?", (person,))
        pets.mind_row(conn, person)
        conn.execute("UPDATE pet_minds SET personality = 'You are calm.', grown_stage = 'baby' WHERE person_id = ?",
                     (person,))
    conn.commit()


def _props(ai, n=-1):
    return ai.sent[n]["response_format"]["json_schema"]["schema"]["properties"]


def test_the_prompt_has_feelings_senses_project_beliefs_and_culture(ai, tmp_db):
    _grown(tmp_db, ALICE, BOB)
    for _ in range(7):
        pf.feel(tmp_db, ALICE, "owner_left")  # 90
    ps.update_presence(tmp_db, {ALICE: True, BOB: False})
    ps._house = {"music": True, "lights_on": 2, "lights": 5}
    me.start_project(tmp_db, ALICE, {"text": "build a pebble tower", "steps": 4, "days": 3}, TODAY)
    me.change_beliefs(tmp_db, ALICE, [{"change": "new", "about": "Bob", "belief": "Bob loves trains."}])
    pc.coin(tmp_db, ALICE, BOB, {"kind": "joke", "text": "the sock that got away"}, {})
    ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.think(tmp_db, ALICE, NOON))
    prompt = ai.prompt
    assert "You feel very lonely." in prompt
    assert "Alice (your person) is home." in prompt and "Music is playing in the house." in prompt
    assert "Your project: build a pebble tower (0 of 4 done, hoping to finish by 2026-12-23)." in prompt
    assert "What you believe: about Bob: Bob loves trains." in prompt
    assert "an in-joke about the sock that got away" in prompt


def test_remember_keeps_the_date(ai, tmp_db):
    _grown(tmp_db, ALICE)
    dentist_day = (date.today() + timedelta(days=2)).isoformat()
    ai.answer = {"thought": "Hm.", "remember": [
        {"text": f"Alice has the dentist on {dentist_day}.", "importance": 3, "date": dentist_day},
        {"text": "Alice likes kiwis.", "importance": 2, "date": "someday"}]}
    asyncio.run(pet_brain.think(tmp_db, ALICE, NOON))
    rows = tmp_db.execute("SELECT text, on_date FROM pet_memories ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [(f"Alice has the dentist on {dentist_day}.", dentist_day),
                                        ("Alice likes kiwis.", None)]


def test_think_follows_up_and_sends_the_message(ai, tmp_db, monkeypatch):
    _grown(tmp_db, ALICE)
    monkeypatch.setattr(pet_brain.random, "random", lambda: 0.99)  # no message by chance
    tmp_db.execute("INSERT INTO pet_memories (person_id, text, on_date) VALUES (?, ?, ?)",
                   (ALICE, "Alice has the dentist today.", TODAY))
    tmp_db.commit()
    ai.answer = {"thought": "Good luck!", "message": "Good luck at the dentist!"}
    asyncio.run(pet_brain.think(tmp_db, ALICE, datetime(2026, 12, 20, 10, 0)))
    assert "message" in _props(ai) and "wish them luck: Alice has the dentist today." in ai.prompt
    assert ai.notified == [(ALICE, "Good luck at the dentist!")]
    assert tmp_db.execute("SELECT followed_up FROM pet_memories").fetchone()[0] == 1


def test_reflect_changes_beliefs_looks_back_on_sunday_and_advances_the_project(ai, tmp_db, monkeypatch):
    _grown(tmp_db, ALICE)
    me.past_self(tmp_db, ALICE)
    me.start_project(tmp_db, ALICE, {"text": "build a pebble tower", "steps": 2, "days": 3}, TODAY)
    monkeypatch.setattr(me.random, "random", lambda: 0.0)
    ai.answer = {"personality": "You are calm.", "interests": [], "forget": [], "dream": "",
                 "beliefs": [{"change": "new", "about": "me", "belief": "I like quiet mornings."}],
                 "looking_back": "I used to hide, now I wave."}
    asyncio.run(pet_brain.reflect(tmp_db, ALICE, TODAY))
    assert "looking_back" in _props(ai) and "beliefs" in _props(ai)
    assert [b["text"] for b in me.beliefs(tmp_db, ALICE)] == ["I like quiet mornings."]
    journal = [(j["kind"], j["text"]) for j in pet_world.journal(tmp_db, ALICE)]
    assert ("self", "I used to hide, now I wave.") in journal
    assert me.project(tmp_db, ALICE)["done"] == 1
    asyncio.run(pet_brain.reflect(tmp_db, ALICE, "2026-12-21"))  # Monday: no looking back
    assert "looking_back" not in _props(ai)


def test_invent_can_start_a_project(ai, tmp_db):
    _grown(tmp_db, ALICE)
    ai.answer = {"kind": "project", "project": {"text": "collect five shiny pebbles", "emoji": "🪨",
                                                 "steps": 5, "days": 4}}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    assert "project" in _props(ai)["kind"]["enum"]
    assert me.project(tmp_db, ALICE)["text"] == "collect five shiny pebbles"
    asyncio.run(pet_brain.invent(tmp_db, ALICE, "2026-12-21"))
    assert "project" not in _props(ai)["kind"]["enum"]  # one at a time


def test_talk_coins_culture_and_cheers_both_up(ai, tmp_db):
    _grown(tmp_db, ALICE, BOB)
    for pet in (ALICE, BOB):
        for _ in range(3):
            pf.feel(tmp_db, pet, "owner_left")
    ai.answer = {"lines": [{"who": "1", "text": "Snow!"}, {"who": "2", "text": "Let's watch it."}],
                 "topic": "snow", "learned_1": "", "learned_2": "",
                 "culture": {"kind": "ritual", "text": "watch the snow at dusk", "place": "window",
                             "moves": ["sit", "watch"], "hour": 16}}
    asyncio.run(pet_brain.talk(tmp_db, ALICE, BOB, TODAY))
    assert _props(ai)["culture"]["properties"]["kind"]["enum"] == ["none", "ritual", "joke", "nickname"]
    assert [r["text"] for r in pc.rituals(tmp_db)] == ["watch the snow at dusk"]
    assert pf.feelings(tmp_db, BOB)["lonely"] < 50


def test_chat_and_tricks_move_feelings(client, ai, tmp_db):
    _grown(tmp_db, ALICE)
    for _ in range(3):
        pf.feel(tmp_db, ALICE, "owner_left")
    ai.answer = {"reply": "Hi!", "remember": [], "practise": "none"}
    client.post(f"/api/pets/{ALICE}/messages", json={"sender": BOB, "text": "Hi"})
    assert pf.feelings(tmp_db, ALICE)["lonely"] == 25


def test_tick_drifts_feelings(ai, tmp_db, monkeypatch):
    monkeypatch.setattr(pf.random, "uniform", lambda a, b: 0)  # no wobble
    monkeypatch.setattr(pet_brain, "_last_tick_at", None)
    _grown(tmp_db, ALICE, BOB)
    for _ in range(6):
        pf.feel(tmp_db, ALICE, "owner_left")  # 80
    ai.answer = {"thought": "Hm.", "kind": "nothing"}
    asyncio.run(pet_brain.tick(datetime(2026, 12, 20, 23, 0)))
    assert pf.feelings(tmp_db, ALICE)["lonely"] < 80


def test_household_view_has_feelings_presence_and_house(client, ai, tmp_db):
    _grown(tmp_db, ALICE)
    ps.update_presence(tmp_db, {ALICE: False})
    ps.update_presence(tmp_db, {ALICE: True})
    ps._house = {"music": True, "lights_on": 1, "lights": 2}
    pc.coin(tmp_db, ALICE, BOB, {"kind": "ritual", "text": "dance at noon", "place": "rug",
                                 "moves": ["dance"], "hour": 12}, {})
    view = client.get("/api/pets/").json()
    mine = next(p for p in view["pets"] if p["person_id"] == ALICE)
    assert mine["mind"]["feelings"] == pf.BASELINE
    assert mine["mind"]["owner_home"] is True and mine["mind"]["owner_since"]
    assert view["house"] == {"music": True, "lights_on": 1, "lights": 2}
    assert [(r["a"], r["place"], r["hour"]) for r in view["rituals"]] == [(ALICE, "rug", 12)]
    page = client.get(f"/api/pets/{ALICE}/journal").json()
    assert set(page) >= {"feelings", "feeling_words", "project", "beliefs", "culture"}


def test_a_date_in_the_past_is_not_kept(ai, tmp_db):
    _grown(tmp_db, ALICE)
    pet_brain.remember(tmp_db, ALICE, [{"text": "Alice skied last week.", "importance": 3, "date": "2020-01-01"},
                                       {"text": "Alice flies to Oulu.", "importance": 3, "date": "2099-01-01"}])
    assert [r[0] for r in tmp_db.execute("SELECT on_date FROM pet_memories ORDER BY id")] == [None, "2099-01-01"]


def test_a_follow_up_stays_due_until_it_is_said(ai, tmp_db, monkeypatch):
    _grown(tmp_db, ALICE)
    monkeypatch.setattr(pet_brain.random, "random", lambda: 0.99)
    tmp_db.execute("INSERT INTO pet_memories (person_id, text, on_date) VALUES (?, ?, ?)",
                   (ALICE, "Alice has the dentist today.", TODAY))
    tmp_db.commit()
    ai.answer = {"thought": "Hm.", "message": ""}
    asyncio.run(pet_brain.think(tmp_db, ALICE, datetime(2026, 12, 20, 10, 0)))
    assert tmp_db.execute("SELECT followed_up FROM pet_memories").fetchone()[0] == 0


def test_feelings_drift_by_the_time_that_really_passed(ai, tmp_db, monkeypatch):
    monkeypatch.setattr(pf.random, "uniform", lambda a, b: 0)
    monkeypatch.setattr(pet_brain, "_last_tick_at", None)
    _grown(tmp_db, ALICE, BOB)
    ai.answer = {"thought": "Hm.", "kind": "nothing"}
    for _ in range(6):
        pf.feel(tmp_db, ALICE, "owner_left")  # 80
    asyncio.run(pet_brain.tick(datetime(2026, 12, 20, 23, 0)))
    after_one_tick = pf.feelings(tmp_db, ALICE)["lonely"]
    asyncio.run(pet_brain.tick(datetime(2026, 12, 21, 1, 0)))  # two hours later
    assert after_one_tick - pf.feelings(tmp_db, ALICE)["lonely"] >= 10


def test_the_house_is_watched_while_the_pets_think(monkeypatch):
    looks = []
    thinking = asyncio.Event()

    async def sense(conn):
        looks.append(1)

    async def slow_tick(now):
        thinking.set()
        await asyncio.sleep(3600)
    monkeypatch.setattr(pet_brain.pet_senses, "sense", sense)
    monkeypatch.setattr(pet_brain, "tick", slow_tick)
    monkeypatch.setattr(pet_brain, "SENSE_SECONDS", 0.01)
    monkeypatch.setattr(pet_brain, "get_connection", lambda: None)

    async def run():
        loop = asyncio.create_task(pet_brain.life_loop())
        await asyncio.sleep(0.1)
        loop.cancel()
    asyncio.run(run())
    assert thinking.is_set() and len(looks) >= 5
