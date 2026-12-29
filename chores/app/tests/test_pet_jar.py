"""The jar of bubbles (pet_jar.py)."""

import asyncio
from datetime import datetime, timedelta

import pet_brain
import pet_jar
import pet_world
import pets
from tests.test_pet_brain import ALICE, BOB, ai, client  # noqa: F401  (fixtures)

EVENING = datetime.now().replace(hour=21, minute=5)


def _talk(conn):
    pet_world.save_talk(conn, ALICE, BOB, [{"person_id": ALICE, "text": "Stay a while?"}], "rain")


def test_a_day_goes_in_the_jar_and_stays(client, tmp_db):
    pet_world.write_journal(tmp_db, ALICE, "trick", "I learned to spin.", "⭐")
    pet_world.write_journal(tmp_db, ALICE, "dream", "I dreamt of socks.", "💤")
    pet_world.write_journal(tmp_db, ALICE, "explore", "Not home yet.", "🗺️", "+2 hours")
    _talk(tmp_db)
    tmp_db.execute("DELETE FROM pet_journal WHERE person_id = ?", (BOB,))
    tmp_db.execute("UPDATE pet_talks SET b = a")  # only Alice's pet lived something today
    assert pet_jar.catch(tmp_db, EVENING) == ALICE
    # the journal and the talks are cleaned up over time; the bubble is not
    tmp_db.execute("DELETE FROM pet_journal")
    tmp_db.execute("DELETE FROM pet_talks")
    tmp_db.commit()
    [bubble] = client.get("/api/pets/jar").json()
    assert bubble["day"] == EVENING.date().isoformat() and bubble["person_id"] == ALICE
    assert {"emoji": "⭐", "text": "I learned to spin."} in bubble["moments"]
    assert not any("dreamt" in m["text"] or "Not home" in m["text"] for m in bubble["moments"])
    assert bubble["lines"] == [{"person_id": ALICE, "text": "Stay a while?"}]
    assert client.get("/api/pets/").json()["bubbles"] == 1


def test_an_empty_day_is_not_caught(ai, tmp_db):
    assert pet_jar.catch(tmp_db, EVENING) is None and pet_jar.count(tmp_db) == 0


def test_every_few_days_and_the_pets_take_turns(ai, tmp_db):
    _talk(tmp_db)
    first = pet_jar.catch(tmp_db, EVENING)
    assert pet_jar.catch(tmp_db, EVENING) is None
    for days_ago, due in ((2, False), (3, True)):
        tmp_db.execute("UPDATE pet_things SET key = ?", ((EVENING - timedelta(days=days_ago)).date().isoformat(),))
        tmp_db.commit()
        assert (pet_jar.catch(tmp_db, EVENING) is not None) == due
    assert {b["person_id"] for b in pet_jar.bubbles(tmp_db)} == {ALICE, BOB} and first


def test_only_the_evening_tick_catches_and_the_pet_knows(ai, tmp_db):
    for person in (ALICE, BOB):
        pets.mind_row(tmp_db, person)
    tmp_db.execute("UPDATE pet_minds SET personality = 'You are calm.', grown_stage = 'egg'")
    _talk(tmp_db)
    ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.tick(EVENING.replace(hour=20)))
    assert pet_jar.count(tmp_db) == 0
    asyncio.run(pet_brain.tick(EVENING))
    assert pet_jar.count(tmp_db) == 1
    assert "bubbles that never pop" in asyncio.run(pet_brain._situation(tmp_db, ALICE))
