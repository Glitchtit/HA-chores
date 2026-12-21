"""Looking ahead and a sense of self (pet_self.py): follow-ups, projects, beliefs."""

from datetime import datetime

import pet_feelings as pf
import pet_self as me
import pet_world
from tests.test_pets import _seed_person

ALICE, BOB = "person.alice", "person.bob"
MORNING = datetime(2026, 12, 22, 10, 30)
EVENING = datetime(2026, 12, 22, 18, 0)


def _memory(conn, text, on_date, followed=0):
    conn.execute("INSERT INTO pet_memories (person_id, text, importance, on_date, followed_up)"
                 " VALUES (?, ?, 3, ?, ?)", (ALICE, text, on_date, followed))
    conn.commit()


def _journal(conn, person=ALICE):
    return [(j["kind"], j["emoji"], j["text"]) for j in pet_world.journal(conn, person)]


# ── Follow-ups ───────────────────────────────────────────────────────────────

def test_luck_in_the_morning_and_asking_in_the_evening(tmp_db):
    _seed_person(tmp_db)
    _memory(tmp_db, "Alice has the dentist on 2026-12-22.", "2026-12-22")
    _memory(tmp_db, "Alice flies to Oulu on 2026-12-25.", "2026-12-25")
    [(memory, kind)] = me.followups(tmp_db, ALICE, MORNING)
    assert (memory["text"], kind) == ("Alice has the dentist on 2026-12-22.", "luck")
    me.followed(tmp_db, memory["id"], kind)
    assert me.followups(tmp_db, ALICE, MORNING) == []
    [(memory, kind)] = me.followups(tmp_db, ALICE, EVENING)
    assert kind == "how"
    me.followed(tmp_db, memory["id"], kind)
    assert me.followups(tmp_db, ALICE, EVENING) == []


def test_asking_the_day_after(tmp_db):
    _seed_person(tmp_db)
    _memory(tmp_db, "Alice had an exam.", "2026-12-21", followed=1)
    assert [k for _, k in me.followups(tmp_db, ALICE, MORNING)] == ["how"]
    _memory(tmp_db, "Alice had a party.", "2026-12-19")  # too long ago
    assert len(me.followups(tmp_db, ALICE, MORNING)) == 1


def test_clean_date():
    assert me.clean_date("2026-12-22") == "2026-12-22"
    assert me.clean_date("22.12.2026") is None and me.clean_date("") is None and me.clean_date(5) is None


# ── Projects ─────────────────────────────────────────────────────────────────

def test_one_project_at_a_time(tmp_db):
    _seed_person(tmp_db)
    assert me.start_project(tmp_db, ALICE, {"text": "build a pebble tower", "emoji": "🪨", "steps": 3, "days": 4},
                            "2026-12-22")
    assert not me.start_project(tmp_db, ALICE, {"text": "learn to whistle", "emoji": "🎵", "steps": 2, "days": 2},
                                "2026-12-22")
    project = me.project(tmp_db, ALICE)
    assert (project["text"], project["steps"], project["done"], project["due_on"]) == \
        ("build a pebble tower", 3, 0, "2026-12-26")
    assert _journal(tmp_db)[0] == ("project", "🪨", "I started something: build a pebble tower.")


def test_start_project_checks_its_input(tmp_db):
    _seed_person(tmp_db)
    assert not me.start_project(tmp_db, ALICE, {"text": "", "steps": 3, "days": 2}, "2026-12-22")
    assert me.start_project(tmp_db, ALICE, {"text": "x" * 200, "emoji": "nope", "steps": 99, "days": 0},
                            "2026-12-22")
    project = me.project(tmp_db, ALICE)
    assert (len(project["text"]), project["emoji"], project["steps"], project["due_on"]) == \
        (me.PROJECT_CHARS, "🎯", 2, "2026-12-23")  # 1 day: at most 2 steps


def test_project_finishes(tmp_db):
    _seed_person(tmp_db)
    me.start_project(tmp_db, ALICE, {"text": "build a pebble tower", "emoji": "🪨", "steps": 2, "days": 4}, "2026-12-22")
    me.advance_project(tmp_db, ALICE, "2026-12-23", rng=lambda: 0.0)
    assert me.project(tmp_db, ALICE)["done"] == 1
    me.advance_project(tmp_db, ALICE, "2026-12-24", rng=lambda: 0.0)
    assert me.project(tmp_db, ALICE) is None
    assert _journal(tmp_db)[0] == ("project", "✅", "I finished it: build a pebble tower!")
    assert pf.feelings(tmp_db, ALICE)["content"] > pf.BASELINE["content"]


def test_project_given_up_when_long_overdue(tmp_db):
    _seed_person(tmp_db)
    me.start_project(tmp_db, ALICE, {"text": "count every star", "emoji": "✨", "steps": 5, "days": 1}, "2026-12-22")
    me.advance_project(tmp_db, ALICE, "2026-12-24", rng=lambda: 0.99)  # 1 day overdue: still trying
    assert me.project(tmp_db, ALICE) is not None
    me.advance_project(tmp_db, ALICE, "2026-12-25", rng=lambda: 0.99)
    assert me.project(tmp_db, ALICE) is None
    assert _journal(tmp_db)[0] == ("project", "✨", "I gave up on count every star. Maybe another time.")


# ── Beliefs ──────────────────────────────────────────────────────────────────

def test_beliefs_grow_weaken_and_turn_out_wrong(tmp_db):
    _seed_person(tmp_db)
    me.change_beliefs(tmp_db, ALICE, [{"change": "new", "about": "Alice", "belief": "Alice loves rain."},
                                      {"change": "new", "about": "me", "belief": "I am brave."}])
    beliefs = me.beliefs(tmp_db, ALICE)
    assert [(b["about"], b["text"], b["confidence"]) for b in beliefs] == \
        [("Alice", "Alice loves rain.", 2), ("me", "I am brave.", 2)]
    rain, brave = beliefs[0]["id"], beliefs[1]["id"]
    me.change_beliefs(tmp_db, ALICE, [{"change": "stronger", "id": rain}, {"change": "weaker", "id": brave}])
    assert [(b["id"], b["confidence"]) for b in me.beliefs(tmp_db, ALICE)] == [(rain, 3), (brave, 1)]
    me.change_beliefs(tmp_db, ALICE, [{"change": "weaker", "id": brave}, {"change": "wrong", "id": rain}])
    assert me.beliefs(tmp_db, ALICE) == []
    assert _journal(tmp_db)[0] == ("self", "💡", "I thought: Alice loves rain. I was wrong!")


def test_beliefs_are_capped_and_checked(tmp_db):
    _seed_person(tmp_db)
    _seed_person(tmp_db, BOB, "Bob")
    me.change_beliefs(tmp_db, ALICE, [{"change": "new", "about": "me", "belief": f"Thing {n}."} for n in range(15)])
    assert len(me.beliefs(tmp_db, ALICE)) == me.MAX_BELIEFS
    me.change_beliefs(tmp_db, BOB, [{"change": "wrong", "id": me.beliefs(tmp_db, ALICE)[0]["id"]},  # not Bob's
                                    {"change": "new", "about": "me", "belief": ""}, "junk", None])
    assert len(me.beliefs(tmp_db, ALICE)) == me.MAX_BELIEFS and me.beliefs(tmp_db, BOB) == []


# ── Looking back ─────────────────────────────────────────────────────────────

def test_past_self_is_kept_a_month(tmp_db):
    _seed_person(tmp_db)
    import pets
    pets.mind_row(tmp_db, ALICE)
    tmp_db.execute("UPDATE pet_minds SET personality = 'You are shy.' WHERE person_id = ?", (ALICE,))
    assert me.past_self(tmp_db, ALICE) == "You are shy."
    tmp_db.execute("UPDATE pet_minds SET personality = 'You are bold.' WHERE person_id = ?", (ALICE,))
    assert me.past_self(tmp_db, ALICE) == "You are shy."
    tmp_db.execute("UPDATE pet_minds SET past_at = datetime('now', '-31 days') WHERE person_id = ?", (ALICE,))
    me.move_on(tmp_db, ALICE)
    assert me.past_self(tmp_db, ALICE) == "You are bold."


# ── Imperfect memory ─────────────────────────────────────────────────────────

def test_hazy_memories():
    old_minor = {"text": "Alice likes kiwis.", "importance": 2, "age_days": 20}
    old_major = {"text": "Alice's birthday is in May.", "importance": 5, "age_days": 20}
    fresh = {"text": "Alice is painting.", "importance": 1, "age_days": 1}
    kept = me.hazy([old_minor, old_major, fresh], rng=lambda: 0.1)
    assert [m["text"] for m in kept] == ["Alice's birthday is in May. (not quite sure)", "Alice is painting."]
    kept = me.hazy([old_minor, old_major, fresh], rng=lambda: 0.9)
    assert [m["text"] for m in kept] == ["Alice likes kiwis.", "Alice's birthday is in May.", "Alice is painting."]


def test_a_project_gets_days_enough_for_its_steps(tmp_db):
    _seed_person(tmp_db)
    me.start_project(tmp_db, ALICE, {"text": "big plan", "steps": 7, "days": 1}, "2026-12-22")
    project = me.project(tmp_db, ALICE)
    assert project["steps"] <= (date_of(project["due_on"]) - date_of("2026-12-22")).days + 1


def date_of(text):
    from datetime import date
    return date.fromisoformat(text)


def test_new_beliefs_are_kept_even_when_old_ones_are_strong(tmp_db):
    _seed_person(tmp_db)
    me.change_beliefs(tmp_db, ALICE, [{"change": "new", "about": "me", "belief": f"Thing {n}."} for n in range(12)])
    tmp_db.execute("UPDATE pet_beliefs SET confidence = 4, updated_at = datetime('now', '-1 day')")
    me.change_beliefs(tmp_db, ALICE, [{"change": "new", "about": "me", "belief": "Snow is soft."}])
    texts = [b["text"] for b in me.beliefs(tmp_db, ALICE)]
    assert "Snow is soft." in texts and len(texts) == me.MAX_BELIEFS


def test_luck_waits_for_message_hours(tmp_db):
    _seed_person(tmp_db)
    _memory(tmp_db, "Alice has the dentist.", "2026-12-22")
    assert me.followups(tmp_db, ALICE, datetime(2026, 12, 22, 8, 0)) == []
    _memory(tmp_db, "Alice had an exam.", "2026-12-21", followed=1)
    assert me.followups(tmp_db, ALICE, datetime(2026, 12, 22, 8, 0)) == []


def test_wrong_belief_reads_well_without_a_full_stop(tmp_db):
    _seed_person(tmp_db)
    me.change_beliefs(tmp_db, ALICE, [{"change": "new", "about": "Alice", "belief": "Alice hates rain"}])
    me.change_beliefs(tmp_db, ALICE, [{"change": "wrong", "id": me.beliefs(tmp_db, ALICE)[0]["id"]}])
    assert _journal(tmp_db)[0][2] == "I thought: Alice hates rain. I was wrong!"
