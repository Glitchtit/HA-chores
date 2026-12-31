"""Wishes the pets make, and how they leave the house (pet_wishes.py)."""

import json

import pet_wishes as pw
import pet_world
from tests.test_pets import _seed_person

ALICE, BOB = "person.alice", "person.bob"


def _people(conn):
    _seed_person(conn, ALICE, "Alice")
    _seed_person(conn, BOB, "Bob")
    conn.execute("UPDATE pet_states SET pet_name = 'Ree' WHERE person_id = ?", (ALICE,))
    conn.commit()


def _status(conn, wish_id):
    return conn.execute("SELECT status FROM pet_wishes WHERE id = ?", (wish_id,)).fetchone()[0]


def _set(conn, wish_id, **values):
    for column, value in values.items():
        conn.execute(f"UPDATE pet_wishes SET {column} = {value} WHERE id = ?", (wish_id,))
    conn.commit()


def _journal(conn, person=ALICE):
    return [(j["kind"], j["emoji"], j["text"]) for j in pet_world.journal(conn, person)]


def test_scrub_removes_names_and_links(tmp_db):
    _people(tmp_db)
    assert pw.scrub(tmp_db, "REE wants alice to see https://x.y/z now") == "a pet wants someone to see now"
    assert pw.scrub(tmp_db, "Bobcats are fine, Bob's are not") == "Bobcats are fine, someone's are not"
    assert len(pw.scrub(tmp_db, "w" * 500)) == pw.WISH_CHARS


def test_same_wish_raises_pressure(tmp_db):
    _people(tmp_db)
    first = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    assert pw.add_wish(tmp_db, BOB, "paint the glass", True, first) == first
    assert pw.add_wish(tmp_db, BOB, "paint the glass", True, first) == first
    wish = pw.open_wishes(tmp_db)[0]
    assert (wish["count"], wish["pets"], wish["pressure"]) == (3, [ALICE, BOB], 4)
    assert len(pw.open_wishes(tmp_db, ALICE)) == 1
    # same_as an id that isn't open makes a new wish
    assert pw.add_wish(tmp_db, BOB, "fly", True, 999) != first


def test_unbuildable_is_a_dream(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "a new hat drawn for me", False, None)
    _set(tmp_db, wish, count=5)
    assert _status(tmp_db, wish) == "dream"
    assert pw.make_ready(tmp_db) is None


def test_make_ready_once_a_week(tmp_db):
    _people(tmp_db)
    strong = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    pw.add_wish(tmp_db, BOB, "draw", True, strong)
    weak = pw.add_wish(tmp_db, BOB, "build a fort", True, None)
    _set(tmp_db, weak, count=2)
    assert pw.make_ready(tmp_db) == strong
    assert _journal(tmp_db)[0] == ("wish", "🌠", "I made a wish: draw on the window")
    assert _journal(tmp_db, BOB)[0][2] == "I made a wish: draw on the window"
    assert pw.make_ready(tmp_db) is None
    _set(tmp_db, strong, ready_at="datetime('now', '-8 days')")
    assert pw.make_ready(tmp_db) == weak


def test_a_lonely_wish_is_not_sent(tmp_db):
    _people(tmp_db)
    pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    assert pw.make_ready(tmp_db) is None


def test_veto_only_while_ready(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    assert not pw.veto(tmp_db, wish)  # still open
    _set(tmp_db, wish, status="'ready'", ready_at="CURRENT_TIMESTAMP")
    assert pw.veto(tmp_db, wish) and _status(tmp_db, wish) == "dropped"
    other = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, other, status="'filed'")
    assert not pw.veto(tmp_db, other) and _status(tmp_db, other) == "filed"


def test_due_after_24_hours(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, status="'ready'", ready_at="CURRENT_TIMESTAMP")
    assert pw.due(tmp_db) == []
    _set(tmp_db, wish, ready_at="datetime('now', '-25 hours')")
    assert [w["id"] for w in pw.due(tmp_db)] == [wish]


def test_sync_shipped(tmp_db, tmp_path):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    _set(tmp_db, wish, status="'filed'", issue_number="7")
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped_issues": [7, 99]}))
    pw.sync_shipped(tmp_db, shipped)
    pw.sync_shipped(tmp_db, shipped)
    assert _status(tmp_db, wish) == "shipped"
    assert [j for j in _journal(tmp_db) if j[1] == "✨"] == [("wish", "✨", "My wish came true: draw on the window")]
    pw.sync_shipped(tmp_db, tmp_path / "missing.json")  # no file: nothing happens


def test_sync_shipped_matches_the_issue_not_the_wish_id(tmp_db, tmp_path):
    """Every house counts wish ids from 1: another house's shipped wish with
    the same id must not make this house's filed wish come true."""
    _people(tmp_db)
    mine = pw.add_wish(tmp_db, ALICE, "juggle snowballs", True, None)
    _set(tmp_db, mine, status="'filed'", issue_number="42")
    shipped = tmp_path / "shipped.json"
    # another house's wish with the same id was issue #17; old-style ids are ignored
    shipped.write_text(json.dumps({"shipped": [mine], "shipped_issues": [17]}))
    pw.sync_shipped(tmp_db, shipped)
    assert _status(tmp_db, mine) == "filed"


def test_expire_after_14_days(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, status="'filed'", count=4, filed_at="datetime('now', '-15 days')")
    young = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, young, status="'filed'", filed_at="datetime('now', '-2 days')")
    pw.expire(tmp_db)
    assert _status(tmp_db, wish) == "open" and _status(tmp_db, young) == "filed"
    assert tmp_db.execute("SELECT count FROM pet_wishes WHERE id = ?", (wish,)).fetchone()[0] == 2


def test_prompt_wishes_keeps_open_and_only_newest_settled(tmp_db):
    _people(tmp_db)
    dreams = [pw.add_wish(tmp_db, ALICE, f"wish {i}", False, None) for i in range(15)]
    _set(tmp_db, dreams[-1], status="'shipped'")  # newest dream came true
    _set(tmp_db, dreams[0], status="'dropped'")   # oldest was stopped
    opens = [pw.add_wish(tmp_db, ALICE, f"build {i}", True, None) for i in range(3)]
    ids = [w["id"] for w in pw.prompt_wishes(tmp_db)]
    assert all(wish in ids for wish in opens)          # every wish still on its way
    settled = [i for i in ids if i not in opens]
    assert len(settled) == 10 and settled == dreams[5:]  # the newest dreams, none older
    assert dreams[0] not in ids                        # a stopped wish is not listed
    assert ids == sorted(ids)


def test_prompt_wishes_caps_the_total(tmp_db):
    _people(tmp_db)
    wishes = [pw.add_wish(tmp_db, ALICE, f"build {i}", True, None) for i in range(40)]
    ids = [w["id"] for w in pw.prompt_wishes(tmp_db)]
    assert len(ids) == pw.WISHES_IN_PROMPT and ids == wishes[-pw.WISHES_IN_PROMPT:]


def test_wishes_of(tmp_db):
    _people(tmp_db)
    kept = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    gone = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, gone, status="'dropped'")
    assert [(w["id"], w["status"]) for w in pw.wishes_of(tmp_db, ALICE)] == [(kept, "open")]
    assert pw.wishes_of(tmp_db, BOB) == []


# ── Filing: the wish leaves the house as a GitHub issue ─────────────────────

import asyncio  # noqa: E402
from datetime import datetime  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402

import pet_brain  # noqa: E402
import pets  # noqa: E402
from tests.test_pet_brain import ai, client  # noqa: E402,F401  (fixtures)

NIGHT = datetime(2026, 12, 21, 23, 0)  # awake hours are over: no thinking in the way
DAY = datetime(2026, 12, 21, 12, 0)


class FakeGitHub:
    def __init__(self):
        self.status = 201
        self.down = False
        self.sent = []

    def handle(self, request):
        if self.down:
            raise httpx.ConnectError("refused")
        self.sent.append(request)
        return httpx.Response(self.status, json={"number": 42, "html_url": "https://github.com/x/42"})


@pytest.fixture
def github(ai, tmp_db, tmp_path, monkeypatch):
    options = tmp_path / "options.json"
    options.write_text(json.dumps({"ai_url": "http://ai.test/v1/", "github_token": "tok"}))
    monkeypatch.setenv("OPTIONS_PATH", str(options))
    fake = FakeGitHub()
    fake.ai = ai
    # one transport for both fakes, routed by host (httpx is shared by every module)
    route = lambda request: (fake if request.url.host == "api.github.com" else ai).handle(request)  # noqa: E731
    real = httpx._client.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(route), **kw))
    monkeypatch.setattr(pw, "SHIPPED_PATH", str(tmp_path / "none.json"))
    tmp_db.execute("UPDATE pet_states SET pet_name = 'Ree' WHERE person_id = ?", (ALICE,))
    for person in (ALICE, BOB):  # hatched already, so the tick asks the AI nothing
        pets.mind_row(tmp_db, person)
    tmp_db.execute("UPDATE pet_minds SET personality = 'You are calm.', grown_stage = 'egg'")
    tmp_db.commit()
    return fake


def _due_wish(conn, text="Ree wishes to draw on the window for Alice"):
    wish = pw.add_wish(conn, ALICE, text, True, None)
    _set(conn, wish, status="'ready'", ready_at="datetime('now', '-25 hours')")
    return wish


def test_file_wish_posts_an_issue(github, tmp_db):
    wish = _due_wish(tmp_db)
    asyncio.run(pet_brain.tick(NIGHT))
    [request] = github.sent
    body = json.loads(request.content)
    assert str(request.url) == "https://api.github.com/repos/Glitchtit/HA-chores/issues"
    assert request.headers["Authorization"] == "Bearer tok"
    assert body["labels"] == ["pet-wish"]
    assert "a pet wishes to draw on the window for someone" in body["body"]
    assert "pet-growth/issue-<the number of this issue>" in body["body"]
    assert "`shipped_issues`" in body["body"] and "pet_growth_shipped.json" in body["body"]
    assert body["title"] == "Pet wish: a pet wishes to draw on the window for someone"
    assert not any(name in json.dumps(body) for name in ("Ree", "Alice", "Bob"))
    row = tmp_db.execute("SELECT status, issue_number, issue_url FROM pet_wishes WHERE id = ?", (wish,)).fetchone()
    assert tuple(row) == ("filed", 42, "https://github.com/x/42")


def test_file_wish_failure_keeps_it_ready(github, tmp_db):
    wish = _due_wish(tmp_db)
    github.status = 401
    asyncio.run(pet_brain.tick(NIGHT))
    github.status, github.down = 201, True
    asyncio.run(pet_brain.tick(NIGHT))
    assert _status(tmp_db, wish) == "ready"
    github.down = False
    asyncio.run(pet_brain.tick(NIGHT))
    assert _status(tmp_db, wish) == "filed"


def test_no_token_no_filing(github, tmp_db, tmp_path, monkeypatch):
    (tmp_path / "options.json").write_text(json.dumps({"ai_url": "http://ai.test/v1/"}))
    wish = _due_wish(tmp_db)
    asyncio.run(pet_brain.tick(NIGHT))
    assert github.sent == [] and _status(tmp_db, wish) == "ready"


def test_hobbies_mode_files_nothing(github, tmp_db, tmp_path):
    (tmp_path / "options.json").write_text(json.dumps(
        {"ai_url": "http://ai.test/v1/", "github_token": "tok", "pet_growth": "hobbies"}))
    _due_wish(tmp_db)
    asyncio.run(pet_brain.tick(NIGHT))
    assert github.sent == []


def test_tick_makes_wishes_ready_and_ships_them(github, tmp_db, tmp_path, monkeypatch):
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, count=2)
    github.ai.answer = {"thought": "Hm."}  # a daytime tick also lets pets think
    asyncio.run(pet_brain.tick(DAY))
    assert _status(tmp_db, wish) == "ready" and github.sent == []
    told = {person for person, text in github.ai.notified if "I made a wish: draw" in text}
    assert told == {ALICE, BOB}
    _set(tmp_db, wish, status="'filed'", issue_number="7")
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped_issues": [7]}))
    monkeypatch.setattr(pw, "SHIPPED_PATH", str(shipped))
    asyncio.run(pet_brain.tick(NIGHT))
    assert _status(tmp_db, wish) == "shipped"


def test_wish_notification_does_not_wake_the_house_at_night(github, tmp_db):
    """Wishes gain pressure in the 02-05 reflect hours, so ready + notify lands at night."""
    wish = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    _set(tmp_db, wish, count=2)
    asyncio.run(pet_brain.tick(datetime(2026, 12, 21, 3, 0)))
    night = [(p, t) for p, t in github.ai.notified if "I made a wish" in t]
    assert night == [], f"phones buzzed at 03:00: {night}"
    assert _status(tmp_db, wish) == "open"


def test_wish_notification_reads_as_two_sentences(github, tmp_db):
    wish = pw.add_wish(tmp_db, ALICE, "draw on the window", True, None)
    _set(tmp_db, wish, count=2)
    github.ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.tick(datetime(2026, 12, 21, 12, 0)))
    [text] = {t for p, t in github.ai.notified if "I made a wish" in t}
    assert "I made a wish: draw on the window. It goes" in text, text


def test_wish_notification_ends_in_one_stop_even_with_exclamation(github, tmp_db):
    wish = pw.add_wish(tmp_db, ALICE, "a red hat!", True, None)
    _set(tmp_db, wish, count=2)
    github.ai.answer = {"thought": "Hm."}
    asyncio.run(pet_brain.tick(datetime(2026, 12, 21, 12, 0)))
    [text] = {t for p, t in github.ai.notified if "I made a wish" in t}
    assert "I made a wish: a red hat. It goes" in text, text


def test_veto_endpoint(client, github, tmp_db):
    wish = _due_wish(tmp_db)
    assert client.post(f"/api/pets/wishes/{wish}/veto").json() == {"ok": True}
    assert _status(tmp_db, wish) == "dropped"
    other = pw.add_wish(tmp_db, ALICE, "fly", True, None)
    _set(tmp_db, other, status="'filed'")
    assert client.post(f"/api/pets/wishes/{other}/veto").status_code == 409


def test_journal_page_has_wishes(client, github, tmp_db):
    _due_wish(tmp_db)
    page = client.get(f"/api/pets/{ALICE}/journal").json()
    assert [(w["status"], w["pets"]) for w in page["wishes"]] == [("ready", 1)]


def test_scrub_leaves_one_letter_names(tmp_db):
    _seed_person(tmp_db, ALICE, "A")
    assert pw.scrub(tmp_db, "I wish I could draw a picture") == "I wish I could draw a picture"


# ── Fixes from the final review ──────────────────────────────────────────────

def test_scrub_removes_each_part_of_a_full_name_and_mentions(tmp_db):
    _seed_person(tmp_db, ALICE, "Anniina Virtanen")
    assert pw.scrub(tmp_db, "paint like Anniina, ask mum Virtanen, ping @octocat about #12") == \
        "paint like someone, ask mum someone, ping octocat about 12"


def test_no_token_no_wish_gets_ready(github, tmp_db, tmp_path):
    (tmp_path / "options.json").write_text(json.dumps({"ai_url": "http://ai.test/v1/"}))
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, count=3)
    github.ai.answer = {"thought": "Hm."}  # a daytime tick also lets pets think
    asyncio.run(pet_brain.tick(DAY))
    assert _status(tmp_db, wish) == "open"


def test_one_wish_filed_per_tick(github, tmp_db):
    first, second = _due_wish(tmp_db, "draw"), _due_wish(tmp_db, "sing")
    asyncio.run(pet_brain.tick(NIGHT))
    assert [_status(tmp_db, first), _status(tmp_db, second)] == ["filed", "ready"]
    assert len(github.sent) == 1


def test_wishing_again_for_a_sent_wish_adds_to_it(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    _set(tmp_db, wish, status="'filed'")
    assert [w["id"] for w in pw.known_wishes(tmp_db)] == [wish]
    assert pw.add_wish(tmp_db, BOB, "paint", True, wish) == wish
    row = tmp_db.execute("SELECT status, count FROM pet_wishes WHERE id = ?", (wish,)).fetchone()
    assert tuple(row) == ("filed", 2)
    _set(tmp_db, wish, status="'dropped'")
    assert pw.add_wish(tmp_db, BOB, "paint", True, wish) != wish  # a stopped wish is not revived


def test_a_removed_person_does_not_break_wishes(tmp_db, tmp_path):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "draw", True, None)
    pw.add_wish(tmp_db, BOB, "draw", True, wish)
    tmp_db.execute("DELETE FROM persons WHERE entity_id = ?", (BOB,))
    tmp_db.commit()
    assert pw.make_ready(tmp_db) == wish
    _set(tmp_db, wish, status="'filed'", issue_number="7")
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped_issues": [7]}))
    pw.sync_shipped(tmp_db, shipped)
    assert _status(tmp_db, wish) == "shipped"


def test_wish_shipped_after_it_expired_still_comes_true(tmp_db, tmp_path):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "paint the window", True, None)
    _set(tmp_db, wish, status="'filed'", issue_number="7", filed_at="datetime('now', '-15 days')")
    pw.expire(tmp_db)  # the update did not reach the house within FILED_DAYS
    assert _status(tmp_db, wish) == "open"
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped_issues": [7]}))
    pw.sync_shipped(tmp_db, str(shipped))
    assert _status(tmp_db, wish) == "shipped"


def test_a_wish_never_filed_does_not_come_true_from_shipped(tmp_db, tmp_path):
    # The shipped list is the repo's; another house's open wish can carry the same id.
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "paint the window", True, None)
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped_issues": [wish]}))
    pw.sync_shipped(tmp_db, str(shipped))
    assert _status(tmp_db, wish) == "open"
    assert [j for j in _journal(tmp_db) if j[1] == "✨"] == []


def test_wish_ready_again_after_expiry_reuses_its_issue(github, tmp_db):
    wish = _due_wish(tmp_db)
    asyncio.run(pet_brain.tick(NIGHT))
    assert len(github.sent) == 1
    _set(tmp_db, wish, filed_at="datetime('now', '-15 days')")
    pw.expire(tmp_db)
    _set(tmp_db, wish, status="'ready'", ready_at="datetime('now', '-25 hours')")
    asyncio.run(pet_brain.tick(NIGHT))
    assert len(github.sent) == 1
    row = tmp_db.execute("SELECT status, issue_number, filed_at > datetime('now', '-1 hour') "
                         "FROM pet_wishes WHERE id = ?", (wish,)).fetchone()
    assert tuple(row) == ("filed", 42, 1)


def test_a_wish_wished_once_is_sent_after_some_days(tmp_db):
    _people(tmp_db)
    lone = pw.add_wish(tmp_db, ALICE, "a music box", True, None)
    dream = pw.add_wish(tmp_db, ALICE, "a nameless colour", False, None)
    _set(tmp_db, dream, created_at="datetime('now', '-9 days')")
    _set(tmp_db, lone, created_at="datetime('now', '-2 days')")
    assert pw.make_ready(tmp_db) is None
    _set(tmp_db, lone, created_at="datetime('now', '-3 days')")
    assert pw.make_ready(tmp_db) == lone


def test_a_wish_built_without_an_issue_comes_true_by_its_words(tmp_db, tmp_path):
    _people(tmp_db)
    built = pw.add_wish(tmp_db, ALICE, "I wish I had a music box to wind up.", True, None)
    other = pw.add_wish(tmp_db, ALICE, "I wish I could juggle.", True, None)
    shipped = tmp_path / "shipped.json"
    shipped.write_text(json.dumps({"shipped_issues": [], "shipped_texts": ["had a music box", ""]}))
    pw.sync_shipped(tmp_db, str(shipped))
    assert (_status(tmp_db, built), _status(tmp_db, other)) == ("shipped", "open")


def test_expired_lone_wish_is_not_sent_again_unwished(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "I wish I had a music box", True, None)
    pw.add_wish(tmp_db, ALICE, "x", True, wish)
    _set(tmp_db, wish, created_at="datetime('now', '-30 days')", status="'filed'", issue_number="42",
         ready_at="datetime('now', '-16 days')", filed_at="datetime('now', '-15 days')")
    pw.expire(tmp_db)
    assert _status(tmp_db, wish) == "open"
    assert pw.open_wishes(tmp_db)[0]["pressure"] == 1
    assert pw.make_ready(tmp_db) is None


def test_expired_two_pet_wish_is_not_sent_again_unwished(tmp_db):
    _people(tmp_db)
    wish = pw.add_wish(tmp_db, ALICE, "I wish I had a music box", True, None)
    pw.add_wish(tmp_db, BOB, "x", True, wish)
    _set(tmp_db, wish, created_at="datetime('now', '-30 days')", last_at="datetime('now', '-29 days')",
         status="'filed'", issue_number="42",
         ready_at="datetime('now', '-16 days')", filed_at="datetime('now', '-15 days')")
    pw.expire(tmp_db)
    assert _status(tmp_db, wish) == "open"
    assert pw.open_wishes(tmp_db)[0]["pressure"] == 2  # still ranked, half as strongly
    assert pw.make_ready(tmp_db) is None
    pw.add_wish(tmp_db, ALICE, "x", True, wish)  # wished again after it expired
    assert pw.make_ready(tmp_db) == wish
