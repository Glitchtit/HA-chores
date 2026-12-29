"""Tests for the pets' paintings: strokes, practice, the chat, the wall."""

import asyncio

import pytest

import pet_brain
import pet_paintings as pp
import pets
from tests.test_pet_brain import ALICE, BOB, NOON, ai, client  # noqa: F401  (fixtures)

CAT = [{"kind": "oval", "colour": "#f58a1f", "x": 50, "y": 60, "w": 50, "h": 40},
       {"kind": "line", "colour": "#2b2b2b", "points": [[20, 20], [40, 30]]},
       {"kind": "fill", "colour": "#e23b3b", "points": [[30, 40], [40, 20], [50, 40]]}]
COVERED = CAT + [{"kind": "box", "colour": "#ffffff", "x": 50, "y": 50, "w": 100, "h": 100}]
TOP = pp.LEVELS[-1]


def _hatched(conn, person=ALICE):
    conn.execute("UPDATE persons SET xp_total = 500 WHERE entity_id = ?", (person,))
    pets.mind_row(conn, person)
    conn.execute("UPDATE pet_minds SET personality = 'You are kind.', grown_stage = 'baby'")
    conn.commit()


def _painted(conn, person=ALICE, title="Cat"):
    return conn.execute("INSERT INTO pet_paintings (person_id, title, strokes, wobble) VALUES (?, ?, '[]', 5)",
                        (person, title)).lastrowid


def _ask_for_cat(client, sender=BOB):
    sent = client.post(f"/api/pets/{ALICE}/messages", json={"sender": sender, "text": "draw me a cat"})
    assert sent.status_code == 200
    return client.get(f"/api/pets/{ALICE}/messages", params={"viewer": sender}).json()[-1]


@pytest.mark.parametrize("strokes", [
    None, "x", [], [None, 3, {}], COVERED,
    [{"kind": "oval", "colour": "#ffffff", "x": 50, "y": 50, "w": 60, "h": 60}],
    [{**CAT[0], "colour": '"/><script>'}], [{**CAT[0], "colour": '#f58a1f"/>'}], [{**CAT[0], "colour": "orange"}],
    [{"kind": "box", "colour": "#2e7031", "x": 50, "y": 50, "w": 100, "h": 100}]  # green on green
    + [{**s, "colour": c} for s, c in zip(CAT, ("#2e7031", "#2c6e2f", "#30742f"))],
    [{**CAT[0], "kind": "script"}], [{**CAT[0], "x": "1\"/>"}],
    [{**CAT[0], "w": float("nan")}], [{"kind": "line", "colour": "#e23b3b", "points": [[1, 2]]}],
])
def test_unusable_strokes_are_no_painting(strokes):
    assert pp.clean(strokes, TOP) == []


def test_strokes_are_kept_on_the_paper_and_capped():
    got = pp.clean([{**CAT[0], "x": 900, "extra": "x"}, *CAT * 20], TOP)
    assert got[0] == {**CAT[0], "x": 100}
    assert len(got) == TOP.strokes[1]
    assert "<script>" not in pp.svg("<script>", got, 5, 1)


def test_paintings_with_colour_names_still_show():
    assert 'fill="#2e7031"' in pp.svg("Old", [{**CAT[0], "colour": "dark green"}], 5, 1)


def test_practice_allows_more_strokes_and_a_steadier_hand():
    levels = [pp.level(n) for n in (0, 2, 3, 8, 500)]
    assert [lv.name for lv in levels] == [
        "First scribbles", "First scribbles", "Finding shapes", "Steady paws", "Little artist"]
    assert pp.schema(levels[0])["maxItems"] < pp.schema(levels[-1])["maxItems"]
    assert levels[0].wobble > levels[-1].wobble


def test_painting_asked_for_in_the_chat(client, ai, tmp_db):
    _hatched(tmp_db)
    ai.answer = {"reply": "Ta-da!", "asked": pet_brain.ASKS_PAINTING, "draw": "an orange cat", "title": "My cat", "strokes": CAT}
    shown = _ask_for_cat(client)
    assert (shown["text"], shown["painting_title"]) == ("Ta-da!", "My cat")
    assert "an orange cat" in ai.prompt and "hardly painted before" in ai.prompt
    image = client.get(f"/api/pets/paintings/{shown['painting_id']}/image")
    assert image.headers["content-type"] == "image/svg+xml" and "<ellipse" in image.text
    assert client.get("/api/pets/").json()["floor_paintings"][0]["title"] == "My cat"

    ai.answer = {"reply": "I like cats.", "draw": ""}
    assert _ask_for_cat(client)["painting_id"] is None


def test_pet_knows_what_it_already_painted_and_decides_before_it_speaks(client, ai, tmp_db):
    _hatched(tmp_db)
    ai.answer = {"reply": "May I paint it?", "asked": pet_brain.ASKS_PAINTING, "draw": "a cat", "title": "My cat", "strokes": CAT}
    _ask_for_cat(client)
    ai.answer = {"reply": "Thank you!", "asked": pet_brain.PRAISES_PAINTING, "draw": "a cat", "title": "My cat", "strokes": CAT}
    assert _ask_for_cat(client)["painting_id"] is None
    lines = [m["content"] for m in ai.sent[-1]["messages"]]
    # its own line: in the pet's words, the pet would copy it into its next reply
    assert "'My cat'" in lines[lines.index("May I paint it?") + 1]
    first, last = (sent["response_format"]["json_schema"]["schema"]["properties"]
                   for sent in (ai.sent[0], ai.sent[-1]))
    assert list(last)[:3] == ["asked", "draw", "reply"]
    # a yes right after a finished painting is not a yes to an offer
    assert pet_brain.ACCEPTS_PAINTING in first["asked"]["enum"]
    assert pet_brain.ACCEPTS_PAINTING not in last["asked"]["enum"]


def test_painting_that_shows_nothing_is_tried_twice_and_owned_up_to(client, ai, tmp_db):
    _hatched(tmp_db)
    ai.answer = {"reply": "Ta-da!", "asked": pet_brain.ASKS_PAINTING, "draw": "a cat", "title": "Snow", "strokes": COVERED}
    shown = _ask_for_cat(client)
    assert shown["painting_id"] is None and "spilled" in shown["text"]
    assert len(ai.sent) == 3
    assert pp.made(tmp_db, ALICE) == 0
    ai.answer = {"reply": "Hi.", "draw": ""}
    _ask_for_cat(client)
    assert "spilled" not in ai.prompt  # or it would say it again


def test_eggs_do_not_paint(client, ai):
    ai.answer = {"reply": "mmm", "asked": pet_brain.ASKS_PAINTING, "draw": "a cat", "title": "Cat", "strokes": CAT}
    assert _ask_for_cat(client)["painting_id"] is None


def test_paints_on_its_own_once_a_day_and_shows_its_person(ai, tmp_db, monkeypatch):
    _hatched(tmp_db)
    monkeypatch.setattr(pet_brain, "EXPLORE_CHANCE", 0)
    monkeypatch.setattr(pet_brain, "PAINT_CHANCE", 1)
    ai.answer = {"title": "The pond", "words": "I saw this!", "strokes": CAT, "thought": "Hm.",
                 "personality": "You are kind.", "interests": ["ponds"], "lines": []}
    asyncio.run(pet_brain.tick(NOON))
    asyncio.run(pet_brain.tick(NOON))
    rows = tmp_db.execute("SELECT with_person, text FROM pet_messages WHERE painting_id IS NOT NULL").fetchall()
    assert [tuple(r) for r in rows] == [(ALICE, "I saw this!")]  # Bob's is still an egg
    assert pets.get_pet_view(tmp_db, ALICE)["mind"]["unread"] >= 1


def test_from_the_floor_to_the_gallery_to_the_wall(client, tmp_db):
    first, second = _painted(tmp_db, title="First"), _painted(tmp_db, BOB, "Second")

    def house():
        got = client.get("/api/pets/").json()
        return [p["title"] for p in got["floor_paintings"]], got["framed"] and got["framed"]["title"]

    def frame(painting_id):
        return client.put("/api/pets/paintings/wall", json={"painting_id": painting_id}).status_code

    assert house() == (["Second", "First"], None)
    assert client.get("/api/pets/paintings").json()["paintings"] == []
    assert frame(first) == 404  # still on the floor

    assert client.post(f"/api/pets/paintings/{first}/pick-up").status_code == 200
    assert house() == (["Second"], None)  # nothing is framed until somebody chooses it
    got = client.get("/api/pets/paintings").json()
    assert [p["title"] for p in got["paintings"]] == ["First"]
    assert got["painters"][ALICE] == {"made": 1, "level": "First scribbles"}
    assert frame(first) == 200
    client.post(f"/api/pets/paintings/{second}/pick-up")
    assert house() == ([], "First")
    assert frame(None) == 200
    assert house() == ([], None)

    assert client.post("/api/pets/paintings/999/pick-up").status_code == 404
    assert client.get("/api/pets/paintings/999/image").status_code == 404
