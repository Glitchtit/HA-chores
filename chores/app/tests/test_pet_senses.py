"""Noticing the real house (pet_senses.py): who is home, music, lights."""

import asyncio

import pet_feelings as pf
import pet_senses as ps
import pets
from tests.test_pets import _seed_person

ALICE, BOB = "person.alice", "person.bob"

STATES = [
    {"entity_id": "person.alice", "state": "home"},
    {"entity_id": "person.bob", "state": "not_home"},
    {"entity_id": "person.carol", "state": "Work"},
    {"entity_id": "media_player.kitchen", "state": "playing", "attributes": {"media_content_type": "music"}},
    {"entity_id": "media_player.tv", "state": "off"},
    {"entity_id": "light.hall", "state": "on"},
    {"entity_id": "light.kitchen", "state": "off"},
    {"entity_id": "light.lamp", "state": "unavailable"},
    {"entity_id": "sensor.secret", "state": "42"},
]


def _people(conn):
    _seed_person(conn, ALICE, "Alice")
    _seed_person(conn, BOB, "Bob")


def test_read_house():
    house = ps.read_house(STATES)
    assert house == {"people": {"person.alice": True, "person.bob": False, "person.carol": False},
                     "music": True, "lights_on": 1, "lights": 2}
    assert ps.read_house([]) == {"people": {}, "music": False, "lights_on": 0, "lights": 0}


def test_first_sighting_is_not_an_event(tmp_db):
    _people(tmp_db)
    assert ps.update_presence(tmp_db, {ALICE: True, BOB: False}) == []
    assert ps.presence(tmp_db, ALICE)["home"] is True


def test_arriving_and_leaving(tmp_db):
    _people(tmp_db)
    ps.update_presence(tmp_db, {ALICE: False, BOB: True})
    assert ps.update_presence(tmp_db, {ALICE: True, BOB: True}) == [(ALICE, "arrived")]
    assert ps.update_presence(tmp_db, {ALICE: True, BOB: False}) == [(BOB, "left")]
    # a person HA doesn't know (yet) changes nothing
    assert ps.update_presence(tmp_db, {}) == []
    assert ps.presence(tmp_db, "person.nobody") == {"home": None, "since": None, "hours": None}


def test_sense_reacts_to_an_arrival(tmp_db, monkeypatch):
    _people(tmp_db)
    states = [dict(s) for s in STATES]
    states[0]["state"] = "not_home"

    async def fake_states():
        return states
    monkeypatch.setattr(ps, "get_states", fake_states)
    asyncio.run(ps.sense(tmp_db))  # first sighting
    states[0]["state"] = "home"
    asyncio.run(ps.sense(tmp_db))
    assert pets.mind_row(tmp_db, ALICE)["thought"] == "Alice is home!"
    assert pf.feelings(tmp_db, ALICE)["lonely"] < pf.BASELINE["lonely"]
    assert ps.latest() == {"music": True, "lights_on": 1, "lights": 2}


def test_sense_without_home_assistant_keeps_the_last_view(tmp_db, monkeypatch):
    _people(tmp_db)

    async def down():
        return None
    monkeypatch.setattr(ps, "get_states", down)
    ps._house = {"music": True, "lights_on": 3, "lights": 4}
    asyncio.run(ps.sense(tmp_db))
    assert ps.latest()["lights_on"] == 3


def test_situation_in_words(tmp_db):
    _people(tmp_db)
    ps.update_presence(tmp_db, {ALICE: True, BOB: False})
    tmp_db.execute("UPDATE pet_presence SET since = datetime('now', '-30 hours') WHERE person_id = ?", (BOB,))
    ps._house = {"music": True, "lights_on": 0, "lights": 5}
    lines = ps.situation(tmp_db, ALICE)
    assert "Alice (your person) is home." in lines
    assert "Bob has been away for more than a day." in lines
    assert "Music is playing in the house." in lines
    assert "All the lights are off." in lines


def test_unknown_or_unavailable_trackers_are_not_leaving():
    house = ps.read_house([{"entity_id": "person.alice", "state": "unavailable"},
                           {"entity_id": "person.bob", "state": "unknown"},
                           {"entity_id": "person.carol", "state": "home"}])
    assert house["people"] == {"person.carol": True}


def test_music_means_music_with_someone_home():
    def house(people_home, kind):
        return ps.read_house([{"entity_id": "person.alice", "state": "home" if people_home else "not_home"},
                              {"entity_id": "media_player.x", "state": "playing",
                               "attributes": {"media_content_type": kind}}])["music"]
    assert house(True, "music") is True
    assert house(True, "tvshow") is False   # the TV is not music
    assert house(False, "music") is False   # a phone playing far away


def test_someone_already_away_at_first_sighting_is_missed_from_then(tmp_db):
    _people(tmp_db)
    ps.update_presence(tmp_db, {ALICE: True, BOB: False})
    assert ps.presence(tmp_db, BOB)["hours"] is not None
    assert ps.presence(tmp_db, ALICE)["hours"] is None


def test_get_states_asks_only_for_people_players_and_lights(monkeypatch):
    import httpx
    import ha_client
    seen = {}

    def handle(request):
        seen["path"], seen["body"] = request.url.path, request.content.decode()
        return httpx.Response(200, text='[{"entity_id": "person.alice", "state": "home", "attributes": {}}]')
    real = httpx.AsyncClient
    monkeypatch.setattr(ha_client.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))
    assert asyncio.run(ha_client.get_states()) == [{"entity_id": "person.alice", "state": "home", "attributes": {}}]
    assert seen["path"].endswith("/api/template") and "states.person" in seen["body"]
