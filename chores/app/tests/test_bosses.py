"""Tests for seasonal boss chores (v0.5.0)."""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date, timedelta

import pytest


def _seed_person(conn, eid, name=None):
    conn.execute(
        "INSERT INTO persons (entity_id, name) VALUES (?, ?)",
        (eid, name or eid),
    )
    conn.commit()


def _seed_chore(conn, cid, category="dishes"):
    conn.execute(
        """INSERT INTO chores (id, name, category, xp_reward, active)
           VALUES (?, ?, ?, 10, 1)""",
        (cid, f"Chore {cid}", category),
    )
    conn.commit()


def _seed_boss(conn, *, status="active", days=7, cosmetic="hat_party", badge=None):
    today = date.today()
    cursor = conn.execute(
        """INSERT INTO boss_events
             (name, description, icon, start_date, end_date, status,
              reward_cosmetic_id, reward_badge_id)
           VALUES (?, '', '👹', ?, ?, ?, ?, ?)""",
        (
            "Test Boss",
            today.isoformat(),
            (today + timedelta(days=days)).isoformat(),
            status,
            cosmetic,
            badge,
        ),
    )
    conn.commit()
    return cursor.lastrowid


def _seed_objective(conn, boss_id, chore_id, target=2):
    conn.execute(
        """INSERT INTO boss_objectives (boss_id, chore_id, target_count)
           VALUES (?, ?, ?)""",
        (boss_id, chore_id, target),
    )
    conn.commit()


# ── Lifecycle ─────────────────────────────────────────────────────────────────

class TestLifecycle:
    def test_get_active_returns_in_window_boss(self, tmp_db):
        import bosses
        _seed_boss(tmp_db)
        b = bosses.get_active(tmp_db)
        assert b is not None
        assert b["status"] == "active"

    def test_get_active_returns_none_when_no_active(self, tmp_db):
        import bosses
        assert bosses.get_active(tmp_db) is None

    def test_get_with_objectives_returns_chore_names(self, tmp_db):
        import bosses
        _seed_chore(tmp_db, 1, category="dishes")
        _seed_chore(tmp_db, 2, category="laundry")
        bid = _seed_boss(tmp_db)
        _seed_objective(tmp_db, bid, 1, target=3)
        _seed_objective(tmp_db, bid, 2, target=2)
        b = bosses.get_with_objectives(tmp_db, bid)
        assert len(b["objectives"]) == 2
        assert {o["chore_id"] for o in b["objectives"]} == {1, 2}
        assert {o["chore_name"] for o in b["objectives"]} == {"Chore 1", "Chore 2"}


# ── State machine ────────────────────────────────────────────────────────────

class TestTick:
    def test_tick_activates_upcoming_boss(self, tmp_db):
        import bosses
        bid = _seed_boss(tmp_db, status="upcoming")
        bosses.tick(tmp_db)
        row = tmp_db.execute(
            "SELECT status FROM boss_events WHERE id = ?", (bid,)
        ).fetchone()
        assert row["status"] == "active"

    def test_tick_expires_overdue_boss(self, tmp_db):
        import bosses
        # Boss with end date in the past
        cursor = tmp_db.execute(
            """INSERT INTO boss_events
                 (name, start_date, end_date, status)
               VALUES ('Old', date('now', '-10 days'), date('now', '-1 day'), 'active')"""
        )
        tmp_db.commit()
        bosses.tick(tmp_db)
        row = tmp_db.execute(
            "SELECT status FROM boss_events WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        assert row["status"] == "expired"


# ── Bump and defeat ──────────────────────────────────────────────────────────

class TestBump:
    def test_bump_increments_objective(self, tmp_db):
        import bosses
        _seed_chore(tmp_db, 1)
        bid = _seed_boss(tmp_db)
        _seed_objective(tmp_db, bid, 1, target=3)
        bosses.bump_on_completion(tmp_db, 1)
        progress = tmp_db.execute(
            "SELECT progress FROM boss_objectives WHERE boss_id = ?", (bid,)
        ).fetchone()["progress"]
        assert progress == 1

    def test_bump_ignored_for_non_objective_chore(self, tmp_db):
        import bosses
        _seed_chore(tmp_db, 1)
        _seed_chore(tmp_db, 99)  # not an objective
        bid = _seed_boss(tmp_db)
        _seed_objective(tmp_db, bid, 1, target=3)
        result = bosses.bump_on_completion(tmp_db, 99)
        assert result is None
        progress = tmp_db.execute(
            "SELECT progress FROM boss_objectives"
        ).fetchone()["progress"]
        assert progress == 0

    def test_completing_all_objectives_defeats_boss(self, tmp_db):
        import bosses
        _seed_person(tmp_db, "person.alice")
        _seed_person(tmp_db, "person.bob")
        _seed_chore(tmp_db, 1)
        _seed_chore(tmp_db, 2)
        bid = _seed_boss(tmp_db, cosmetic="hat_party")
        _seed_objective(tmp_db, bid, 1, target=2)
        _seed_objective(tmp_db, bid, 2, target=1)

        bosses.bump_on_completion(tmp_db, 1)
        bosses.bump_on_completion(tmp_db, 1)
        result = bosses.bump_on_completion(tmp_db, 2)
        assert result is not None
        assert result["status"] == "defeated"

        # Cosmetic granted to every person
        owners = tmp_db.execute(
            "SELECT person_id FROM person_cosmetics WHERE cosmetic_id = 'hat_party'"
        ).fetchall()
        assert {r["person_id"] for r in owners} == {"person.alice", "person.bob"}

    def test_defeat_is_idempotent(self, tmp_db):
        import bosses
        _seed_person(tmp_db, "person.alice")
        _seed_chore(tmp_db, 1)
        bid = _seed_boss(tmp_db, cosmetic="hat_party")
        _seed_objective(tmp_db, bid, 1, target=1)
        bosses.bump_on_completion(tmp_db, 1)
        # Further bumps shouldn't re-grant
        bosses.bump_on_completion(tmp_db, 1)
        bosses.bump_on_completion(tmp_db, 1)
        owners_count = tmp_db.execute(
            "SELECT COUNT(*) AS c FROM person_cosmetics WHERE cosmetic_id = 'hat_party'"
        ).fetchone()["c"]
        assert owners_count == 1

    def test_no_active_boss_no_bump(self, tmp_db):
        import bosses
        _seed_chore(tmp_db, 1)
        # No boss seeded
        result = bosses.bump_on_completion(tmp_db, 1)
        assert result is None


# ── Arrival: chores left too long ────────────────────────────────────────────

def _seed_instance(conn, chore_id, days_late, status="overdue"):
    conn.execute(
        "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, ?)",
        (chore_id, (date.today() - timedelta(days=days_late)).isoformat(), status),
    )
    conn.commit()


def _news(conn, key):
    import json
    rows = [(r["person_id"], json.loads(r["payload"])) for r in
            conn.execute("SELECT person_id, payload FROM pending_celebrations WHERE seen_at IS NULL")]
    return {pid: p[key] for pid, p in rows if key in p}


class TestArrival:
    @pytest.mark.parametrize("late,comes", [
        ([6], False), ([7], True), ([3, 3], False), ([3, 3, 3], True), ([6, 6, 2], False), ([], False),
    ])
    def test_rule(self, tmp_db, late, comes):
        import bosses
        for i, days in enumerate(late, 1):
            _seed_chore(tmp_db, i)
            _seed_instance(tmp_db, i, days)
        assert bool(bosses.arrive(tmp_db)) is comes

    @pytest.mark.parametrize("category", ["dishes", "laundry", "cleaning", "trash", "cooking", "upkeep", "other"])
    def test_the_most_overdue_chore_decides_which_boss(self, tmp_db, category):
        import bosses
        _seed_person(tmp_db, "person.alice")
        _seed_chore(tmp_db, 1, category)
        _seed_chore(tmp_db, 2, "other" if category == "dishes" else "dishes")
        _seed_instance(tmp_db, 1, 9)
        _seed_instance(tmp_db, 2, 8)
        boss = bosses.arrive(tmp_db)
        assert (boss["category"], boss["name"]) == (category, bosses.BOSSES[category][0])
        assert boss["reward_cosmetic_id"] == bosses.BOSSES[category][1]  # None if it were not in the catalog
        assert boss["description"] == "Chore 1 was 9 days late"
        assert _news(tmp_db, "boss_arrived")["person.alice"]["hits"] == 2

    def test_filled_up_with_chores_of_its_type_that_are_due(self, tmp_db):
        import bosses
        for cid, cat, late, status in ((1, "laundry", 7, "overdue"), (2, "dishes", 0, "pending"),
                                       (3, "laundry", -2, "pending"), (4, "laundry", -20, "pending")):
            _seed_chore(tmp_db, cid, cat)
            _seed_instance(tmp_db, cid, late, status)
        assert [o["chore_id"] for o in bosses.arrive(tmp_db)["objectives"]] == [1, 3]

    def test_one_at_a_time_and_then_quiet(self, tmp_db):
        import bosses
        _seed_chore(tmp_db, 1)
        _seed_instance(tmp_db, 1, 7)
        today = date.today()
        assert bosses.arrive(tmp_db, today)
        gone = today + timedelta(days=bosses.STAYS)
        assert bosses.arrive(tmp_db, today) is None
        assert bosses.tick(tmp_db, gone - timedelta(days=1))["expired"] == 0
        assert bosses.tick(tmp_db, gone)["expired"] == 1
        quiet = gone + timedelta(days=bosses.RESTS)
        assert bosses.arrive(tmp_db, quiet - timedelta(days=1)) is None
        assert bosses.arrive(tmp_db, quiet)

    def test_leaving_replaces_the_arrival_news(self, tmp_db):
        import bosses
        _seed_person(tmp_db, "person.alice")
        _seed_chore(tmp_db, 1)
        _seed_instance(tmp_db, 1, 7)
        bosses.arrive(tmp_db)
        bosses.tick(tmp_db, date.today() + timedelta(days=bosses.STAYS))
        assert _news(tmp_db, "boss_arrived") == {}
        assert _news(tmp_db, "boss_left")["person.alice"]["name"] == "Dishzilla"


class TestSpoils:
    def _fight(self, conn):
        import bosses
        for p in ("person.alice", "person.bob"):
            _seed_person(conn, p)
        for c in (1, 2):
            _seed_chore(conn, c)
            _seed_instance(conn, c, 8)
        return bosses.arrive(conn)

    def test_everyone_is_paid_and_told_but_who_saw_it(self, tmp_db):
        import bosses
        self._fight(tmp_db)
        assert bosses.bump_on_completion(tmp_db, 1, seen_by="person.alice") is None
        won = bosses.bump_on_completion(tmp_db, 2, seen_by="person.alice")
        assert (won["coins"], won["reward"]["id"]) == (bosses.COINS, "hat_teacup")
        assert {r["tokens"] for r in tmp_db.execute("SELECT tokens FROM persons")} == {bosses.COINS}
        told = _news(tmp_db, "boss_defeated")
        assert set(told) == {"person.bob"} and told["person.bob"]["reward"]["name"] == "Teacup"
        assert _news(tmp_db, "boss_arrived") == {}

    @pytest.mark.parametrize("gone", ["UPDATE chores SET active = 0 WHERE id = 2", "DELETE FROM chores WHERE id = 2"])
    def test_a_chore_that_is_gone_does_not_keep_it_alive(self, tmp_db, gone):
        import bosses
        boss = self._fight(tmp_db)
        bosses.bump_on_completion(tmp_db, 1)
        tmp_db.execute(gone)
        bosses.tick(tmp_db)
        assert bosses.get_with_objectives(tmp_db, boss["id"])["status"] == "defeated"
        assert set(_news(tmp_db, "boss_defeated")) == {"person.alice", "person.bob"}

    def test_no_chores_left_is_no_win(self, tmp_db):
        import bosses
        boss = self._fight(tmp_db)
        tmp_db.execute("UPDATE chores SET active = 0")
        bosses.tick(tmp_db)
        assert bosses.get_with_objectives(tmp_db, boss["id"])["status"] == "expired"
        assert _news(tmp_db, "boss_defeated") == _news(tmp_db, "boss_left") == {}


# ── Through the API ──────────────────────────────────────────────────────────

@pytest.fixture
def client(tmp_db):
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as c:
        for p in ("a", "b"):
            tmp_db.execute("INSERT INTO persons (entity_id, name, ha_user_id) VALUES (?, ?, ?)", (f"person.{p}", p, p))
        _seed_chore(tmp_db, 901, "laundry")
        _seed_instance(tmp_db, 901, 8)
        yield c


def _days(start, end):
    today = date.today()
    return {"name": "Planned", "start_date": str(today + timedelta(days=start)),
            "end_date": str(today + timedelta(days=end)), "objectives": [{"chore_id": 901}]}


def test_the_news_skips_who_is_looking_not_who_did_it(client, tmp_db):
    """Person a marks a chore done for b on their own screen: a saw the win, b did not."""
    import bosses
    bosses.arrive(tmp_db)
    objective = client.get("/api/bosses/active").json()["objectives"][0]
    won = client.post(f"/api/assignments/{objective['instance_id']}/complete", headers={"X-Remote-User-Id": "a"},
                      json={"completed_by": "person.b", "shown_in_app": True}).json()
    assert won["boss_defeated"]["reward"]["id"] == "hat_basket"
    assert set(_news(tmp_db, "boss_defeated")) == {"person.b"}
    done = client.get("/api/assignments/", params={"status": "completed", "person": "person.b"}).json()
    assert [ci["chore_id"] for ci in done] == [901]  # in b's history, though it was nobody's
    # It was the overdue one itself that got done
    assert tmp_db.execute("SELECT COUNT(*) FROM chore_instances WHERE status = 'overdue'").fetchone()[0] == 0


def test_a_planned_boss_far_ahead_does_not_keep_others_away(client, tmp_db):
    import bosses
    planned = client.post("/api/bosses/", json=_days(100, 107)).json()
    assert client.post("/api/bosses/", json=_days(105, 110)).status_code == 409
    assert client.delete(f"/api/bosses/{planned['id']}").status_code == 200
    client.post("/api/bosses/", json=_days(100, 107))
    assert bosses.arrive(tmp_db)


def test_no_boss_comes_right_before_a_planned_one(client, tmp_db):
    import bosses
    client.post("/api/bosses/", json=_days(3, 9))
    assert bosses.arrive(tmp_db) is None


def test_cancelling_takes_the_arrival_news_back(client, tmp_db):
    import bosses
    boss = bosses.arrive(tmp_db)
    client.delete(f"/api/bosses/{boss['id']}")
    assert _news(tmp_db, "boss_arrived") == {}
    assert bosses.arrive(tmp_db) is None


@pytest.mark.parametrize("bad", [{"objectives": []}, {"end_date": "soon"}])
def test_a_boss_that_cannot_be_fought_is_refused(client, bad):
    assert client.post("/api/bosses/", json={**_days(0, 5), **bad}).status_code == 422
