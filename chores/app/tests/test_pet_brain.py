"""Tests for the living pets: thoughts, wants, memory, chat. The AI is faked."""

import asyncio
import base64
import json
import os
import time
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

import pet_brain
import pets
from tests.test_pets import _seed_chore, _seed_overdue, _seed_person

ALICE, BOB = "person.alice", "person.bob"
NOON = datetime(2026, 12, 20, 12, 0)


class FakeAi:
    """Stands in for the llama.cpp server at the HTTP level."""

    def __init__(self):
        self.answer = {}
        self.content = None  # raw reply text, when it should not be valid
        self.models = [{"id": "m1", "status": {"value": "loaded"}}]
        self.finish = "stop"
        self.down = False
        self.sent = []

    def handle(self, request):
        if self.down:
            raise httpx.ConnectError("refused")
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": self.models})
        self.sent.append(json.loads(request.content))
        content = self.content if self.content is not None else json.dumps(self.answer)
        return httpx.Response(200, json={
            "choices": [{"finish_reason": self.finish, "message": {"content": content}}]
        })

    @property
    def prompt(self):
        return json.dumps(self.sent[-1]["messages"], ensure_ascii=False)


@pytest.fixture
def ai(tmp_db, tmp_path, monkeypatch):
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"ai_url": "http://ai.test/v1/"}))
    monkeypatch.setenv("OPTIONS_PATH", str(options))
    fake = FakeAi()
    real = httpx.AsyncClient
    monkeypatch.setattr(pet_brain.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(fake.handle), **kw))

    async def unknown():
        return None
    monkeypatch.setattr(pet_brain, "get_sun_state", unknown)
    monkeypatch.setattr(pet_brain, "get_weather_state", unknown)

    fake.notified = []

    async def notify(person, name, text):
        fake.notified.append((person, text))
    monkeypatch.setattr(pet_brain, "notify_pet_message", notify)
    monkeypatch.setattr(pet_brain.random, "random", lambda: 0.0)
    monkeypatch.setattr(pet_brain, "PAINT_CHANCE", 0)  # test_pet_paintings.py turns it on

    _seed_person(tmp_db, ALICE, "Alice")
    _seed_person(tmp_db, BOB, "Bob")
    return fake


@pytest.fixture
def client(ai, monkeypatch):
    async def idle():
        return None
    monkeypatch.setattr(pet_brain, "life_loop", idle)
    from main import app
    with TestClient(app) as c:
        yield c


def _think(conn, now=NOON):
    asyncio.run(pet_brain.think(conn, ALICE, now))


def _set_want(conn, kind, target):
    pets.mind_row(conn, ALICE)
    conn.execute(
        """UPDATE pet_minds SET want_kind = ?, want_target = ?, want_text = 'please',
                                want_at = CURRENT_TIMESTAMP WHERE person_id = ?""",
        (kind, target, ALICE),
    )
    conn.commit()


def _memories(conn):
    return [r["text"] for r in conn.execute(
        "SELECT text FROM pet_memories WHERE person_id = ? ORDER BY id", (ALICE,))]


# ── AI server ────────────────────────────────────────────────────────────────

def test_feature_is_off_without_a_url(tmp_db, monkeypatch):
    monkeypatch.setenv("OPTIONS_PATH", "/nonexistent")
    _seed_person(tmp_db)
    assert pets.get_pet_view(tmp_db, ALICE)["mind"] is None
    asyncio.run(pet_brain.tick(NOON))  # must not call anything


def test_uses_the_loaded_model_and_never_swaps(ai, tmp_db):
    ai.models = [{"id": "big", "status": {"value": "unloaded"}},
                 {"id": "small", "status": {"value": "loaded"}}]
    ai.answer = {"thought": "Bubbles."}
    _think(tmp_db)
    assert ai.sent[-1]["model"] == "small"

    ai.models = ai.models[:1]
    with pytest.raises(pet_brain.AiUnavailable):
        _think(tmp_db)
    assert len(ai.sent) == 1


def test_plain_server_without_model_status_works(ai, tmp_db):
    ai.models = [{"id": "only"}]
    ai.answer = {"thought": "Bubbles."}
    _think(tmp_db)
    assert ai.sent[-1]["model"] == "only"


@pytest.mark.parametrize("broken", [
    {"content": "not json"}, {"content": "[1, 2]"}, {"content": "{}"},
    {"content": '{"thought": 5}'}, {"finish": "length"}, {"down": True},
])
def test_unusable_answer_changes_nothing(ai, tmp_db, broken):
    for key, value in broken.items():
        setattr(ai, key, value)
    with pytest.raises(pet_brain.AiUnavailable):
        _think(tmp_db)
    mind = pets.mind_row(tmp_db, ALICE)
    assert mind["thought"] == "" and mind["thought_at"] is None


# ── Life ─────────────────────────────────────────────────────────────────────

def test_tick_hatches_then_thinks_once_per_two_hours(ai, tmp_db):
    ai.answer = {"personality": "You are shy.", "interests": ["bubbles", 7, ""],
                 "thought": "Hmm."}
    asyncio.run(pet_brain.tick(NOON))
    assert len(ai.sent) == 4  # two pets, each hatched and had a thought
    view = pets.get_pet_view(tmp_db, ALICE)["mind"]
    assert view["personality"] == "You are shy."
    assert view["interests"] == ["bubbles"]
    assert view["thought"] == "Hmm."

    asyncio.run(pet_brain.tick(NOON))
    assert len(ai.sent) == 4
    tmp_db.execute("UPDATE pet_minds SET thought_at = datetime('now', '-3 hours')")
    asyncio.run(pet_brain.tick(NOON))
    assert len(ai.sent) == 6


def test_pets_hatch_from_different_temperaments(ai, tmp_db):
    ai.answer = {"personality": "You are.", "interests": [], "thought": "Hmm."}
    asyncio.run(pet_brain.tick(NOON))
    asked = [m["messages"][1]["content"] for m in ai.sent if "Invent" in m["messages"][1]["content"]]
    assert pet_brain.TEMPERAMENTS[0] in asked[0] and pet_brain.TEMPERAMENTS[1] in asked[1]


def test_night_reflection_runs_once_and_keeps_important_memories(ai, tmp_db):
    ai.answer = {"personality": "You are shy.", "interests": ["bubbles"], "thought": "Hmm."}
    asyncio.run(pet_brain.tick(NOON))
    pet_brain.remember(tmp_db, ALICE, [{"text": "Minor.", "importance": 2},
                                       {"text": "Major.", "importance": 5}])
    ids = [r["id"] for r in tmp_db.execute("SELECT id FROM pet_memories ORDER BY id")]
    ai.answer = {"personality": "", "interests": ["snow"], "forget": [*ids, 999, "x"]}
    before = len(ai.sent)
    night = datetime(2026, 12, 21, 3, 0)
    asyncio.run(pet_brain.tick(night))
    asyncio.run(pet_brain.tick(night))
    assert len(ai.sent) == before + 2  # once per pet, no thoughts at night
    assert _memories(tmp_db) == ["Major."]
    mind = pets.mind_row(tmp_db, ALICE)
    assert mind["personality"] == "You are shy."  # empty answer keeps the old one
    assert json.loads(mind["interests"]) == ["snow"]


def test_messages_owner_at_most_once_a_day_in_daytime(ai, tmp_db):
    ai.answer = {"thought": "Hmm.", "message": "Hello you!"}
    _think(tmp_db, datetime(2026, 12, 20, 9, 0))
    assert ai.notified == []
    _think(tmp_db)
    _think(tmp_db)
    assert ai.notified == [(ALICE, "Hello you!")]
    assert pets.get_pet_view(tmp_db, ALICE)["mind"]["unread"] == 1
    _think(tmp_db, datetime(2026, 12, 21, 12, 0))
    assert len(ai.notified) == 2


# ── Memory ───────────────────────────────────────────────────────────────────

def test_memory_is_cleaned_deduplicated_and_capped(ai, tmp_db, monkeypatch):
    monkeypatch.setattr(pet_brain, "MAX_MEMORIES", 3)
    pet_brain.remember(tmp_db, ALICE, [
        {"text": " Alice  bakes. ", "importance": 99}, {"text": "alice bakes."}, "junk"])
    assert _memories(tmp_db) == ["Alice bakes."]
    for word in ("Snow", "Rain", "Wind", "Frost"):
        pet_brain.remember(tmp_db, ALICE, [{"text": word, "importance": 1}])
    assert _memories(tmp_db) == ["Alice bakes.", "Wind", "Frost"]
    pet_brain.remember(tmp_db, ALICE, None)


def test_same_fact_in_other_words_is_stored_once(ai, tmp_db):
    for text in ("Alice's sister Elin is visiting on 2026-12-24 (julafton).",
                 "Alice's sister Elin is visiting on 2026-12-24 (Christmas Eve).",
                 "Alice's sister Elin works as a nurse in Turku."):
        pet_brain.remember(tmp_db, ALICE, [{"text": text, "importance": 5}])
    assert len(_memories(tmp_db)) == 2


def test_two_appointments_on_different_days_are_both_remembered(ai, tmp_db):
    d1 = date.today() + timedelta(days=2)
    d2 = d1 + timedelta(days=7)
    for d in (d1, d2):
        pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {d}.",
                                            "importance": 4, "date": d.isoformat()}])
    days = [r[0] for r in tmp_db.execute("SELECT on_date FROM pet_memories ORDER BY id")]
    assert days == [d1.isoformat(), d2.isoformat()]


@pytest.mark.parametrize("dates", [("DAY", None), (None, "DAY"), ("DAY", "2020-01-01")])
@pytest.mark.parametrize("text", ["Alice and Bob will play a mystery game at the manor.",
                                  "Alice and Bob will play a mystery game on DAY."])
def test_same_fact_is_stored_once_when_the_ai_leaves_out_the_date(ai, tmp_db, text, dates):
    day = (date.today() + timedelta(days=2)).isoformat()
    for d in dates:
        pet_brain.remember(tmp_db, ALICE, [{"text": text.replace("DAY", day), "importance": 5,
                                            "date": d and d.replace("DAY", day)}])
    # Stored once, and the day is kept for the follow-up whichever came first
    assert [r[0] for r in tmp_db.execute("SELECT on_date FROM pet_memories")] == [day]


def test_a_new_appointment_is_not_taken_for_a_past_or_undated_one(ai, tmp_db):
    day = (date.today() + timedelta(days=2)).isoformat()
    for text, d in (("Alice has a dentist appointment.", None),
                    ("Alice had a dentist appointment on 2020-01-01.", "2020-01-01"),
                    (f"Alice has a dentist appointment on {day}.", day)):
        pet_brain.remember(tmp_db, ALICE, [{"text": text, "importance": 4, "date": d}])
    assert len(_memories(tmp_db)) == 3


def test_recall_prefers_the_topic(ai, tmp_db, monkeypatch):
    monkeypatch.setattr(pet_brain, "MEMORIES_IN_PROMPT", 1)
    pet_brain.remember(tmp_db, ALICE, [{"text": "Alice likes snow.", "importance": 4},
                                       {"text": "Alice works at a bakery.", "importance": 2}])
    assert pet_brain.recall(tmp_db, ALICE, "")[0]["text"] == "Alice likes snow."
    assert pet_brain.recall(tmp_db, ALICE, "any news from the bakeries?")[0]["text"] \
        == "Alice works at a bakery."


# ── Wants ────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kind,target,hint", [
    ("chat", "", "Chat with your pet"),
    ("chore", "dishes", "Do a dishes chore"),
    ("item", "particle_snow", "Buy Snowfall in the shop"),
])
def test_want_says_how_to_grant_it(ai, tmp_db, kind, target, hint):
    _set_want(tmp_db, kind, target)
    assert pets.get_pet_view(tmp_db, ALICE)["mind"]["want_hint"] == hint


def test_want_must_be_one_of_the_offered(ai, tmp_db):
    _seed_chore(tmp_db)
    ai.answer = {"thought": "Hmm.", "want": "2", "want_text": "Clean plates"}
    _think(tmp_db)
    mind = pets.mind_row(tmp_db, ALICE)
    assert (mind["want_kind"], mind["want_target"]) == ("chore", "dishes")
    # An active want is kept: no new one is asked for
    _think(tmp_db)
    assert "want" not in ai.sent[-1]["response_format"]["json_schema"]["schema"]["properties"]

    tmp_db.execute("UPDATE pet_minds SET want_at = datetime('now', '-4 days')")
    ai.answer["want"] = "77"
    _think(tmp_db)
    assert pets.mind_row(tmp_db, ALICE)["want_kind"] is None


def _complete(client, conn, person):
    iid = _seed_overdue(conn, 1, assigned_to=person)
    return iid, client.post(f"/api/assignments/{iid}/complete", json={"completed_by": person}).json()


def test_wanted_chore_gives_extra_happiness_once(client, tmp_db):
    _seed_chore(tmp_db)
    tmp_db.execute("UPDATE pet_states SET happiness = 10")
    _set_want(tmp_db, "chore", "dishes")
    assert _complete(client, tmp_db, ALICE)[1]["pet_delta"] == 17
    assert _complete(client, tmp_db, ALICE)[1]["pet_delta"] == 7


def test_anyone_can_do_the_wanted_chore(client, tmp_db):
    _seed_chore(tmp_db)
    happiness = lambda: tmp_db.execute(
        "SELECT happiness FROM pet_states WHERE person_id = ?", (ALICE,)).fetchone()[0]
    tmp_db.execute("UPDATE pet_states SET happiness = 10")
    _set_want(tmp_db, "chore", "laundry")
    _complete(client, tmp_db, BOB)  # dishes: not what the pet wished for
    assert (happiness(), pets.mind_row(tmp_db, ALICE)["want_kind"]) == (10, "chore")

    _set_want(tmp_db, "chore", "dishes")
    iid, result = _complete(client, tmp_db, BOB)
    assert result["pet_delta"] == 7  # the bonus goes to the pet that wished
    assert (happiness(), pets.mind_row(tmp_db, ALICE)["want_kind"]) == (20, None)
    assert client.post(f"/api/assignments/{iid}/undo", json={}).status_code == 200
    assert happiness() == 10


def test_bought_item_fulfils_the_want(client, tmp_db):
    item = tmp_db.execute(
        "SELECT id FROM cosmetics WHERE unlock_type = 'shop' AND hidden = 0 LIMIT 1").fetchone()["id"]
    tmp_db.execute("UPDATE persons SET tokens = 9999")
    _set_want(tmp_db, "item", item)
    client.post(f"/api/cosmetics/{ALICE}/purchase", json={"cosmetic_id": item})
    assert pets.mind_row(tmp_db, ALICE)["want_kind"] is None


def test_chat_and_thought_do_not_block_undo(client, ai, tmp_db):
    _seed_chore(tmp_db)
    iid, _ = _complete(client, tmp_db, ALICE)
    ai.answer = {"reply": "Hi!", "remember": [{"text": "Alice said hi.", "importance": 1}]}
    assert client.post(f"/api/pets/{ALICE}/messages",
                       json={"sender": ALICE, "text": "hey"}).status_code == 200
    ai.answer = {"thought": "Hmm."}
    _think(tmp_db)
    assert client.post(f"/api/assignments/{iid}/undo", json={}).status_code == 200


# ── Chat ─────────────────────────────────────────────────────────────────────

def test_chat_stores_both_sides_and_remembers_who_said_it(client, ai, tmp_db):
    pets.mind_row(tmp_db, ALICE)
    tmp_db.execute("UPDATE pet_minds SET last_chat_at = datetime('now', '-20 hours')")
    _set_want(tmp_db, "chat", "")
    assert client.get("/api/pets/").json()["pets"][0]["mind"]["company"] == 60

    ai.answer = {"reply": "Ooh, bread!",
                 "remember": [{"text": "Bob bakes bread.", "importance": 4}]}
    sent = client.post(f"/api/pets/{ALICE}/messages", json={"sender": BOB, "text": "I bake"})
    assert sent.json() == {"reply": "Ooh, bread!"}

    log = client.get(f"/api/pets/{ALICE}/messages", params={"viewer": BOB}).json()
    assert [(m["sender_name"], m["text"]) for m in log] == [("Bob", "I bake"), (None, "Ooh, bread!")]
    # Each person has their own conversation with a pet.
    assert client.get(f"/api/pets/{ALICE}/messages", params={"viewer": ALICE}).json() == []
    assert client.get(f"/api/pets/{ALICE}/messages").json() == []
    mind = client.get("/api/pets/").json()["pets"][0]["mind"]
    assert (mind["company"], mind["want"], mind["unread"]) == (100, None, 0)

    memory = client.get(f"/api/pets/{ALICE}/memories").json()[0]
    assert memory["source"] == "Bob"
    client.post(f"/api/pets/{ALICE}/messages", json={"sender": ALICE, "text": "news?"})
    assert "Bob bakes bread." in ai.prompt and "Bob: I bake" not in ai.prompt

    client.delete(f"/api/pets/{BOB}/memories/{memory['id']}")  # another pet's: no effect
    assert len(client.get(f"/api/pets/{ALICE}/memories").json()) == 1
    client.delete(f"/api/pets/{ALICE}/memories/{memory['id']}")
    assert client.get(f"/api/pets/{ALICE}/memories").json() == []


JPEG = b"\xff\xd8\xff\xe0 a small photo"
PHOTO = "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()


def _send_photo(client, text=""):
    return client.post(f"/api/pets/{ALICE}/messages",
                       json={"sender": BOB, "text": text, "images": [PHOTO]})


def test_chat_picture_is_seen_stored_and_shown_again(client, ai):
    ai.answer = {"reply": "A cake!", "remember": []}
    assert _send_photo(client).status_code == 200  # a picture needs no text
    assert ai.sent[-1]["messages"][-1]["content"][1]["image_url"]["url"] == PHOTO

    log = client.get(f"/api/pets/{ALICE}/messages", params={"viewer": BOB}).json()
    assert [(m["text"], len(m["images"])) for m in log] == [("", 1), ("A cake!", 0)]
    path = f"messages/images/{log[0]['images'][0]}"
    got = client.get(f"/api/pets/{ALICE}/{path}")
    assert (got.content, got.headers["content-type"]) == (JPEG, "image/jpeg")
    assert client.get(f"/api/pets/{BOB}/{path}").status_code == 404

    # A follow-up question can be about it, and other prompts know there was one.
    client.post(f"/api/pets/{ALICE}/messages", json={"sender": BOB, "text": "what colour?"})
    assert PHOTO in ai.prompt and "Bob: [sent a picture]" in ai.prompt


def test_only_the_latest_pictures_are_shown_again(client, ai, monkeypatch):
    monkeypatch.setattr(pet_brain, "PICTURES_IN_PROMPT", 1)
    ai.answer = {"reply": "Nice!", "remember": []}
    for text in ("first", "second", "third"):
        _send_photo(client, text)
    shown = [m["content"][0]["text"] for m in ai.sent[-1]["messages"] if isinstance(m["content"], list)]
    assert shown == ["Bob: second [sent a picture]", "Bob: third"]


def test_a_model_that_cannot_see_is_not_sent_pictures(client, ai):
    ai.models[0]["architecture"] = {"input_modalities": ["text"]}
    ai.answer = {"reply": "I can't see it!", "remember": []}
    assert _send_photo(client, "look").status_code == 200
    assert "image_url" not in ai.prompt and "cannot see pictures" in ai.prompt


def test_chat_when_ai_is_down_keeps_nothing(client, ai):
    ai.down = True
    resp = client.post(f"/api/pets/{ALICE}/messages", json={"sender": ALICE, "text": "hey"})
    assert resp.status_code == 503 and "napping" in resp.json()["detail"]
    assert client.get(f"/api/pets/{ALICE}/messages", params={"viewer": ALICE}).json() == []


@pytest.mark.parametrize("pet,body,status", [
    ("person.nobody", {"sender": ALICE, "text": "hey"}, 404),
    (ALICE, {"sender": "person.nobody", "text": "hey"}, 404),
    (ALICE, {"sender": ALICE, "text": "   "}, 422),
    (ALICE, {"sender": ALICE, "text": "x" * 501}, 422),
    (ALICE, {"sender": ALICE, "images": ["data:image/svg+xml;base64,PHN2Zz4="]}, 422),
    (ALICE, {"sender": ALICE, "images": ["data:image/jpeg;base64,PHN2Zz4="]}, 422),
    (ALICE, {"sender": ALICE, "images": ["data:image/jpeg;base64,/9j/"] * 5}, 422),
])
def test_chat_rejects_bad_input(client, ai, pet, body, status):
    assert client.post(f"/api/pets/{pet}/messages", json=body).status_code == status
    assert ai.sent == []


def test_seen_clears_unread(client, ai, tmp_db):
    ai.answer = {"thought": "Hmm.", "message": "Hello you!"}
    _think(tmp_db)
    log = client.get(f"/api/pets/{ALICE}/messages", params={"viewer": ALICE}).json()
    assert [m["text"] for m in log] == ["Hello you!"]
    assert client.get(f"/api/pets/{ALICE}/messages", params={"viewer": BOB}).json() == []
    client.put(f"/api/pets/{ALICE}/messages/seen")
    assert pets.get_pet_view(tmp_db, ALICE)["mind"]["unread"] == 0


def test_old_lines_are_sorted_into_conversations(ai, tmp_db):
    from database import _migrate
    rows = [(BOB, "hi", "2026-12-01 10:00:00"), (None, "hi Bob", "2026-12-01 10:00:00"),
            (None, "miss you", "2026-12-01 12:00:00")]
    tmp_db.executemany(
        "INSERT INTO pet_messages (person_id, sender, text, created_at) VALUES (?, ?, ?, ?)",
        [(ALICE, *r) for r in rows])
    _migrate(tmp_db)
    got = tmp_db.execute("SELECT text, with_person FROM pet_messages ORDER BY id").fetchall()
    assert [tuple(r) for r in got] == [("hi", BOB), ("hi Bob", BOB), ("miss you", ALICE)]


# ── Local-time dates ──────────────────────────────────────────────────────────

def _ahead_of_utc(monkeypatch):
    """Set the process time zone to UTC-3 (POSIX: 3 h ahead of UTC)."""
    old_tz = os.environ.get("TZ")
    monkeypatch.setenv("TZ", "UTC-3")
    time.tzset()

    def restore():
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()
    return restore


def test_local_day_uses_the_process_time_zone(ai, tmp_db, monkeypatch):
    restore = _ahead_of_utc(monkeypatch)
    try:
        assert pet_brain._local_day("2026-12-20 22:30:00") == "2026-12-21"
    finally:
        restore()


def test_situation_dates_memories_in_local_time(ai, tmp_db, monkeypatch):
    restore = _ahead_of_utc(monkeypatch)
    try:
        tmp_db.execute(
            """INSERT INTO pet_memories (person_id, text, created_at)
               VALUES (?, 'went to the dentist', '2026-12-20 22:30:00')""",
            (ALICE,))
        tmp_db.commit()
        text = asyncio.run(pet_brain._situation(tmp_db, ALICE))
        assert "went to the dentist (2026-12-21" in text
    finally:
        restore()


def _spoken(d):  # the prompt asks for "real dates", which the AI often writes in words
    return f"{d.day} {d.strftime('%B')}"


def _memory_rows(conn):
    return [tuple(r) for r in conn.execute("SELECT text, on_date FROM pet_memories ORDER BY id")]


def test_second_appointment_without_date_field_is_not_dropped(ai, tmp_db):
    d1, d2 = date.today() + timedelta(days=3), date.today() + timedelta(days=10)
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {_spoken(d1)}.",
                                        "importance": 4, "date": d1.isoformat()}])
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {_spoken(d2)}.",
                                        "importance": 4, "date": None}])
    assert len(_memory_rows(tmp_db)) == 2, _memory_rows(tmp_db)


def test_undated_memory_does_not_take_another_appointments_day(ai, tmp_db):
    d1, d2 = date.today() + timedelta(days=3), date.today() + timedelta(days=10)
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {_spoken(d1)}.",
                                        "importance": 4, "date": None}])
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {_spoken(d2)}.",
                                        "importance": 4, "date": d2.isoformat()}])
    rows = _memory_rows(tmp_db)
    assert not any(_spoken(d1) in text and on == d2.isoformat() for text, on in rows), rows


@pytest.mark.parametrize("written", [lambda d: f"{d.isoformat()}", lambda d: f"{d.day}.{d.month}"],
                         ids=["iso", "dotted"])
def test_same_appointment_written_two_ways_is_one_memory(ai, tmp_db, written):
    d = date.today() + timedelta(days=3)
    for text in (f"Alice has a dentist appointment on {_spoken(d)}.",
                 f"Alice has a dentist appointment on {written(d)}."):
        pet_brain.remember(tmp_db, ALICE, [{"text": text, "importance": 4, "date": d.isoformat()}])
    assert len(_memory_rows(tmp_db)) == 1, _memory_rows(tmp_db)


def test_iso_dates_still_kept_apart(ai, tmp_db):
    d1, d2 = date.today() + timedelta(days=3), date.today() + timedelta(days=10)
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {d1}.", "date": None}])
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment on {d2}.", "date": None}])
    assert len(_memory_rows(tmp_db)) == 2


def test_a_changed_time_on_the_same_day_is_a_new_memory(ai, tmp_db):
    # Both hours are above 12, so at most one of them can be the date's own day number.
    d = date.today() + timedelta(days=3)
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment at 15 on {_spoken(d)}.",
                                        "importance": 4, "date": d.isoformat()}])
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice has a dentist appointment moved to 14 on {_spoken(d)}.",
                                        "importance": 4, "date": d.isoformat()}])
    assert len(_memory_rows(tmp_db)) == 2, _memory_rows(tmp_db)


def test_a_changed_amount_on_the_same_day_is_a_new_memory(ai, tmp_db):
    d = date.today() + timedelta(days=3)
    pet_brain.remember(tmp_db, ALICE, [{"text": "Alice needs to buy 3 birthday candles.",
                                        "importance": 4, "date": d.isoformat()}])
    pet_brain.remember(tmp_db, ALICE, [{"text": "Alice needs to buy 40 birthday candles.",
                                        "importance": 4, "date": d.isoformat()}])
    assert len(_memory_rows(tmp_db)) == 2, _memory_rows(tmp_db)


def test_an_amount_matching_the_date_is_a_new_memory(ai, tmp_db):
    # Two amounts, each of them the number written out in today's date.
    today = date.today()
    if today.month == today.day:
        pytest.skip("the month and the day are the same number today")
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice will buy {today.month} candles",
                                        "importance": 4, "date": today.isoformat()}])
    pet_brain.remember(tmp_db, ALICE, [{"text": f"Alice will buy {today.day} candles",
                                        "importance": 4, "date": today.isoformat()}])
    assert len(_memory_rows(tmp_db)) == 2, _memory_rows(tmp_db)


# ── Which day a chat line was said ───────────────────────────────────────────

def _said(conn, days_ago, sender, text):
    when = datetime.now().astimezone() - timedelta(days=days_ago)
    conn.execute(
        """INSERT INTO pet_messages (person_id, sender, with_person, text, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (ALICE, sender, ALICE, text,
         when.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    return (f"[Said on {when:%A %Y-%m-%d}, when 'tomorrow' meant"
            f" {when + timedelta(days=1):%A %Y-%m-%d}]")


def test_chat_history_says_which_day_each_part_is_from(tmp_db, ai):
    old = _said(tmp_db, 1, ALICE, "The game is tomorrow!")
    _said(tmp_db, 1, None, "How exciting!")
    ai.answer = {"reply": "Good luck today!", "remember": []}
    asyncio.run(pet_brain.chat(tmp_db, ALICE, ALICE, "Good morning"))
    today = f"[Today, {date.today():%A %Y-%m-%d}]"
    assert [m["content"] for m in ai.sent[-1]["messages"][1:]] == [
        old, "Alice: The game is tomorrow!", "How exciting!", today, "Alice: Good morning"]

    # later the same day: no second line for today
    asyncio.run(pet_brain.chat(tmp_db, ALICE, ALICE, "Hello again"))
    assert [m["content"] for m in ai.sent[-1]["messages"]].count(today) == 1


def test_thoughts_and_nights_see_the_day_of_each_chat_line(tmp_db, ai):
    line = _said(tmp_db, 1, ALICE, "The game is tomorrow!") + "\\nAlice: The game is tomorrow!"
    ai.answer = {"thought": "Hm.", "remember": []}
    _think(tmp_db)
    assert line in ai.prompt
    for night in (pet_brain.reflect, pet_brain.invent):
        ai.answer = {}
        asyncio.run(night(tmp_db, ALICE, date.today().isoformat()))
        assert line in ai.prompt
