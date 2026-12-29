"""The AI side of growing: inventing hobbies, making wishes, teaching friends.
The AI is faked, as in test_pet_brain.py."""

import asyncio
import json
from datetime import datetime

import pet_brain
import pet_hobbies as ph
import pet_wishes as pw
import pets
from tests.test_pet_brain import ALICE, BOB, NOON, ai, client  # noqa: F401  (fixtures)

TODAY = "2026-12-21"
NIGHT = datetime(2026, 12, 21, 3, 0)
PAINTING = {"name": "Painting", "emoji": "🎨", "place": "window",
            "moves": ["sit", "watch", "scratch"], "line": "I painted the rain."}


def _grown(conn, *people):
    for person in people:
        conn.execute("UPDATE persons SET xp_total = 300 WHERE entity_id = ?", (person,))
        pets.mind_row(conn, person)
        conn.execute("UPDATE pet_minds SET personality = 'You are calm.', grown_stage = 'baby',"
                     " reflected_on = ? WHERE person_id = ?", (TODAY, person))
    conn.commit()


def _options(monkeypatch, tmp_path, **values):
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"ai_url": "http://ai.test/v1/", **values}))
    monkeypatch.setenv("OPTIONS_PATH", str(options))


def _painting(conn, person=ALICE, strength=40):
    ph.add_hobby(conn, person, ph.check_hobby(PAINTING, []), "chat", strength)


def _invents(ai):
    return [s for s in ai.sent if "hobby" in s["response_format"]["json_schema"]["schema"]["properties"]
            and "kind" in s["response_format"]["json_schema"]["schema"]["properties"]]


def _schema(ai):
    return _invents(ai)[-1]["response_format"]["json_schema"]["schema"]["properties"]


def test_invent_adds_a_hobby(ai, tmp_db):
    _grown(tmp_db, ALICE)
    ai.answer = {"kind": "hobby", "hobby": PAINTING, "wish": "", "buildable": False, "same_as": 0}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    hobby = ph.hobbies(tmp_db, ALICE)[0]
    assert (hobby["id"], hobby["strength"], hobby["origin"]) == ("painting", 40, "chat")
    assert pets.mind_row(tmp_db, ALICE)["invented_on"] == TODAY
    schema = _schema(ai)
    assert schema["hobby"]["properties"]["moves"]["items"]["enum"] == ph.MOVES
    assert schema["hobby"]["properties"]["place"]["enum"] == ph.PLACES
    assert schema["kind"]["enum"] == ["hobby", "project", "wish", "nothing"]


def test_invent_rejects_a_bad_hobby(ai, tmp_db):
    _grown(tmp_db, ALICE)
    ai.answer = {"kind": "hobby", "hobby": {**PAINTING, "name": "Painting Alice"}}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    assert ph.hobbies(tmp_db, ALICE) == []


def test_invent_makes_no_wishes_in_hobbies_mode(ai, tmp_db, tmp_path, monkeypatch):
    _options(monkeypatch, tmp_path, pet_growth="hobbies")
    _grown(tmp_db, ALICE)
    ai.answer = {"kind": "wish", "wish": "draw on the window", "buildable": True, "same_as": 0}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    assert _schema(ai)["kind"]["enum"] == ["hobby", "project", "nothing"]
    assert pw.open_wishes(tmp_db) == []


def test_invent_ignores_a_wish_without_words(ai, tmp_db):
    _grown(tmp_db, ALICE)
    ai.answer = {"kind": "wish", "wish": ",", "buildable": True, "same_as": 0}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    assert pw.known_wishes(tmp_db) == []


def test_invent_makes_a_wish(ai, tmp_db):
    _grown(tmp_db, ALICE, BOB)
    ai.answer = {"kind": "wish", "wish": "draw on the window", "buildable": True, "same_as": 0}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    first = pw.open_wishes(tmp_db)[0]
    assert (first["text"], first["pets"]) == ("draw on the window", [ALICE])
    ai.answer = {"kind": "wish", "wish": "paint the glass", "buildable": True, "same_as": first["id"]}
    asyncio.run(pet_brain.invent(tmp_db, BOB, TODAY))
    assert f"{first['id']}: draw on the window" in ai.prompt
    assert pw.open_wishes(tmp_db)[0]["pets"] == [ALICE, BOB]


def test_invent_sees_the_chats(ai, tmp_db):
    _grown(tmp_db, ALICE)
    tmp_db.execute("INSERT INTO pet_messages (person_id, sender, with_person, text) VALUES (?, ?, ?, ?)",
                   (ALICE, BOB, BOB, "Do you like to draw?"))
    tmp_db.commit()
    ai.answer = {"kind": "nothing"}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    assert "Bob: Do you like to draw?" in ai.prompt and ph.hobbies(tmp_db, ALICE) == []


def test_tick_invents_once_a_night_after_reflect(ai, tmp_db, tmp_path, monkeypatch):
    _grown(tmp_db, ALICE)  # BOB stays an egg
    ai.answer = {"kind": "nothing", "personality": "You are calm.", "interests": [], "forget": [], "dream": ""}
    asyncio.run(pet_brain.tick(NIGHT))
    asyncio.run(pet_brain.tick(NIGHT))
    assert len(_invents(ai)) == 1
    assert pets.mind_row(tmp_db, BOB)["invented_on"] is None
    _options(monkeypatch, tmp_path, pet_growth="off")
    tmp_db.execute("UPDATE pet_minds SET invented_on = NULL")
    tmp_db.commit()
    asyncio.run(pet_brain.tick(NIGHT))
    assert len(_invents(ai)) == 1


def test_talk_teaches_a_hobby(ai, tmp_db):
    _grown(tmp_db, ALICE, BOB)
    tmp_db.execute("UPDATE pet_states SET pet_name = 'Ree' WHERE person_id = ?", (ALICE,))
    tmp_db.commit()
    _painting(tmp_db)
    ai.answer = {"lines": [{"who": "1", "text": "I paint!"}, {"who": "2", "text": "Show me!"}],
                 "topic": "painting", "learned_1": "", "learned_2": "", "taught_1": "painting"}
    asyncio.run(pet_brain.talk(tmp_db, ALICE, BOB, TODAY))
    schema = ai.sent[-1]["response_format"]["json_schema"]["schema"]["properties"]
    assert schema["taught_1"]["enum"] == ["none", "painting"] and "taught_2" not in schema
    hobby = ph.hobbies(tmp_db, BOB)[0]
    assert (hobby["id"], hobby["strength"], hobby["origin"]) == ("painting", 20, "Ree")


def test_chat_mention_strengthens(client, ai, tmp_db):
    _grown(tmp_db, ALICE)
    _painting(tmp_db)
    ai.answer = {"reply": "I love it!", "remember": [], "practise": "none", "hobby": "painting"}
    client.post(f"/api/pets/{ALICE}/messages", json={"sender": BOB, "text": "How is the painting going?"})
    assert ph.hobbies(tmp_db, ALICE)[0]["strength"] == 55
    assert ai.sent[-1]["response_format"]["json_schema"]["schema"]["properties"]["hobby"]["enum"] == ["none", "painting"]


def test_reflect_fades_hobbies(ai, tmp_db):
    _grown(tmp_db, ALICE)
    _painting(tmp_db)
    tmp_db.execute("UPDATE pet_hobbies SET created_at = datetime('now', '-2 days')")
    tmp_db.commit()
    ai.answer = {"personality": "You are calm.", "interests": [], "forget": [], "dream": ""}
    asyncio.run(pet_brain.reflect(tmp_db, ALICE, TODAY))
    assert ph.hobbies(tmp_db, ALICE)[0]["strength"] == 37


def test_situation_lists_hobbies_and_wishes(ai, tmp_db):
    _grown(tmp_db, ALICE)
    _painting(tmp_db)
    pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.think(tmp_db, ALICE, NOON))
    assert "Your hobbies: painting." in ai.prompt
    assert "You wish: draw on the window." in ai.prompt


def test_invent_prompt_does_not_grow_with_every_wish_ever_made(ai, tmp_db):
    _grown(tmp_db, ALICE)
    for i in range(300):
        pw.add_wish(tmp_db, ALICE, f"I wish I could wear outfit {i} with shiny boots and splash",
                    False, None)
    ai.answer = {"kind": "nothing"}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    [invent_call] = _invents(ai)  # the wish list is only in the prompt when wishing is on
    assert "wish" in invent_call["response_format"]["json_schema"]["schema"]["properties"]["kind"]["enum"]
    assert len(invent_call["messages"][1]["content"]) < 8000


def test_invent_can_match_a_wish_already_sent(ai, tmp_db):
    _grown(tmp_db, ALICE)
    wish = pw.add_wish(tmp_db, BOB, "draw on the window", True, None)
    tmp_db.execute("UPDATE pet_wishes SET status = 'filed' WHERE id = ?", (wish,))
    tmp_db.commit()
    ai.answer = {"kind": "wish", "wish": "paint the glass", "buildable": True, "same_as": wish}
    asyncio.run(pet_brain.invent(tmp_db, ALICE, TODAY))
    assert f"{wish}: draw on the window" in ai.prompt
    assert tmp_db.execute("SELECT COUNT(*), MAX(count) FROM pet_wishes").fetchone()[:] == (1, 2)
