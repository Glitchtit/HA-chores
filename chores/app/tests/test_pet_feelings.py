"""Feelings that carry over (pet_feelings.py). No AI."""

import pet_feelings as pf
import pets
from tests.test_pets import _seed_person

ALICE = "person.alice"


def _feelings(conn):
    return pf.feelings(conn, ALICE)


def test_a_new_pet_starts_at_its_baseline(tmp_db):
    _seed_person(tmp_db)
    assert _feelings(tmp_db) == pf.BASELINE


def test_events_nudge_feelings_within_bounds(tmp_db):
    _seed_person(tmp_db)
    pf.feel(tmp_db, ALICE, "chat")
    after = _feelings(tmp_db)
    assert after["lonely"] == max(0, pf.BASELINE["lonely"] + pf.EVENTS["chat"]["lonely"])
    assert after["content"] == pf.BASELINE["content"] + pf.EVENTS["chat"]["content"]
    for _ in range(10):
        pf.feel(tmp_db, ALICE, "owner_left")
    assert _feelings(tmp_db)["lonely"] == 100
    for _ in range(10):
        pf.feel(tmp_db, ALICE, "chat")
    assert _feelings(tmp_db)["lonely"] == 0


def test_unknown_event_changes_nothing(tmp_db):
    _seed_person(tmp_db)
    pf.feel(tmp_db, ALICE, "levitated")
    assert _feelings(tmp_db) == pf.BASELINE


def test_drift_back_toward_baseline(tmp_db):
    _seed_person(tmp_db)
    for _ in range(4):
        pf.feel(tmp_db, ALICE, "owner_left")  # lonely 20 → 60
    pf.drift(tmp_db, ALICE, hours=1, owner_away_hours=0, noise=lambda: 0)
    assert _feelings(tmp_db)["lonely"] == 56  # 10% of the way back per hour
    pf.drift(tmp_db, ALICE, hours=24, owner_away_hours=0, noise=lambda: 0)
    assert abs(_feelings(tmp_db)["lonely"] - 20) <= 4


def test_missing_the_owner_raises_loneliness(tmp_db):
    _seed_person(tmp_db)
    pf.drift(tmp_db, ALICE, hours=24, owner_away_hours=30, noise=lambda: 0)
    assert _feelings(tmp_db)["lonely"] >= 55


def test_noise_moves_moods_a_little(tmp_db):
    _seed_person(tmp_db)
    pf.drift(tmp_db, ALICE, hours=0.1, owner_away_hours=0, noise=lambda: 3)
    assert all(_feelings(tmp_db)[f] == pf.BASELINE[f] + 3 for f in pf.FEELINGS)


def test_words_for_the_prompt():
    assert pf.words({"lonely": 85, "content": 50, "curious": 70, "restless": 10}) == \
        "very lonely, quite curious, very calm"
    assert pf.words(pf.BASELINE) == "settled"


def test_bad_stored_feelings_fall_back(tmp_db):
    _seed_person(tmp_db)
    pets.mind_row(tmp_db, ALICE)
    tmp_db.execute("UPDATE pet_minds SET feelings = 'nonsense' WHERE person_id = ?", (ALICE,))
    assert _feelings(tmp_db) == pf.BASELINE
