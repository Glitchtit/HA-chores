"""Tests for the Chores API endpoints."""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from datetime import date, timedelta


@pytest.fixture
def client(tmp_db):
    """Create a test client with a temporary database."""
    import database as db_module
    # Patch main to use the tmp db
    from main import app
    with TestClient(app) as c:
        yield c


class TestHealth:
    def test_health_returns_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["db_tables"] > 0


class TestChores:
    def test_create_chore(self, client):
        resp = client.post("/api/chores/", json={
            "name": "Vacuum Living Room",
            "difficulty": "medium",
            "xp_reward": 15,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Vacuum Living Room"
        assert data["xp_reward"] == 15
        assert data["active"] is True

    def test_list_chores(self, client):
        client.post("/api/chores/", json={"name": "Chore A"})
        client.post("/api/chores/", json={"name": "Chore B"})
        resp = client.get("/api/chores/")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    def test_update_chore(self, client):
        create_resp = client.post("/api/chores/", json={"name": "Old Name"})
        chore_id = create_resp.json()["id"]
        resp = client.put(f"/api/chores/{chore_id}", json={"name": "New Name"})
        assert resp.status_code == 200
        assert resp.json()["name"] == "New Name"

    def test_delete_chore(self, client):
        create_resp = client.post("/api/chores/", json={"name": "Delete Me"})
        chore_id = create_resp.json()["id"]
        resp = client.delete(f"/api/chores/{chore_id}")
        assert resp.status_code == 204

    def test_delete_chore_with_completions_is_refused(self, client, tmp_db):
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.mira', 'Mira')")
        tmp_db.commit()
        cid = client.post("/api/chores/", json={"name": "Rake leaves", "xp_reward": 50}).json()["id"]
        iid = client.post("/api/assignments/", json={
            "chore_id": cid, "due_date": date.today().isoformat(),
            "assigned_to": "person.mira", "created_by": "person.mira",
        }).json()["id"]
        assert client.post(f"/api/assignments/{iid}/complete", json={"completed_by": "person.mira"}).status_code == 200
        before = client.get("/api/gamification/leaderboard").json()["entries"][0]["xp_month"]
        assert before == 50

        resp = client.delete(f"/api/chores/{cid}")

        assert resp.status_code == 409
        assert resp.json()["detail"] == "This chore has completions; deactivate it instead"
        assert client.get(f"/api/chores/{cid}").status_code == 200
        assert client.get("/api/gamification/leaderboard").json()["entries"][0]["xp_month"] == 50

    def test_deactivate_chore_clears_its_open_instances(self, client, tmp_db):
        """WRE-733: a switched-off chore leaves Today and the open list HA polls."""
        cid = client.post("/api/chores/", json={"name": "Water plants", "recurrence": "daily"}).json()["id"]
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'overdue')",
            (cid, yesterday),
        )
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status, completed_by, completed_at, xp_awarded) "
            "VALUES (?, ?, 'completed', 'person.a', ?, 10)",
            (cid, yesterday, f"{yesterday} 10:00:00"),
        )
        tmp_db.commit()
        assert any(i["chore_id"] == cid for i in client.get("/api/assignments/today").json())

        resp = client.put(f"/api/chores/{cid}", json={"active": False})
        assert resp.status_code == 200 and resp.json()["active"] is False

        assert [i for i in client.get("/api/assignments/today").json() if i["chore_id"] == cid] == []
        open_ = client.get("/api/assignments/", params={"status": "pending,claimed,overdue"}).json()
        assert [i for i in open_ if i["chore_id"] == cid] == []
        statuses = [r[0] for r in tmp_db.execute(
            "SELECT status FROM chore_instances WHERE chore_id = ?", (cid,)).fetchall()]
        assert statuses == ["completed"]

    def test_startup_clears_open_instances_of_inactive_chores(self, tmp_db):
        """WRE-733: chores switched off before the fix lose their open instances on start."""
        tmp_db.execute("INSERT INTO chores (name, active) VALUES ('Old', 0)")
        cid = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tmp_db.execute("INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'overdue')", (cid, yesterday))
        tmp_db.execute("INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'completed')", (cid, yesterday))
        tmp_db.commit()

        from main import app
        with TestClient(app):
            statuses = [r[0] for r in tmp_db.execute(
                "SELECT status FROM chore_instances WHERE chore_id = ?", (cid,)).fetchall()]
        assert statuses == ["completed"]

    def test_get_nonexistent_chore(self, client):
        resp = client.get("/api/chores/99999")
        assert resp.status_code == 404

    @pytest.mark.parametrize("recurrence", ["FREQ=WEEKLY", "weekly:monday"])
    def test_create_chore_rejects_bad_recurrence(self, client, recurrence):
        resp = client.post("/api/chores/", json={"name": "Bad Rule", "recurrence": recurrence})
        assert resp.status_code == 422
        # The chore must not have been created
        assert client.get("/api/chores/", params={"active_only": True}).json() == []

    @pytest.mark.parametrize("recurrence", [
        "", "daily", "weekly:mon", "weekly:mon,wed,fri", "weekly:tue,thu,sat",
        "weekly:sat", "weekly:sun", "biweekly:even", "biweekly:odd", "monthly:1", "every:61",
    ])
    def test_create_chore_accepts_ui_presets(self, client, recurrence):
        resp = client.post("/api/chores/", json={"name": "Preset", "recurrence": recurrence})
        assert resp.status_code == 201
        assert resp.json()["recurrence"] == recurrence

    def test_update_chore_rejects_bad_recurrence(self, client):
        chore_id = client.post("/api/chores/", json={"name": "Updatable"}).json()["id"]
        resp = client.put(f"/api/chores/{chore_id}", json={"recurrence": "FREQ=WEEKLY"})
        assert resp.status_code == 422
        assert client.get(f"/api/chores/{chore_id}").json()["recurrence"] is None

    @pytest.mark.parametrize("field,value", [
        ("difficulty", "Medium"),
        ("difficulty", "normal"),
        ("assignment_mode", "rotate"),
    ])
    def test_create_chore_rejects_unknown_enum_value(self, client, field, value):
        resp = client.post("/api/chores/", json={"name": "Water plants", field: value})
        assert resp.status_code == 422
        # The chore must not have been created
        assert client.get("/api/chores/", params={"active_only": True}).json() == []

    def test_update_chore_rejects_unknown_difficulty(self, client):
        chore_id = client.post("/api/chores/", json={"name": "Water plants"}).json()["id"]
        resp = client.put(f"/api/chores/{chore_id}", json={"difficulty": "normal"})
        assert resp.status_code == 422


class TestAssignments:
    def test_create_instance(self, client, tmp_db):
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.test', 'Test')")
        tmp_db.commit()

        chore = client.post("/api/chores/", json={"name": "Test Chore"}).json()
        resp = client.post("/api/assignments/", json={
            "chore_id": chore["id"],
            "due_date": "2025-06-01",
            "assigned_to": "person.test",
        })
        assert resp.status_code == 201
        assert resp.json()["assigned_to"] == "person.test"

    def test_complete_instance(self, client, tmp_db):
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.test', 'Test')")
        tmp_db.commit()

        chore = client.post("/api/chores/", json={"name": "Test Chore", "xp_reward": 10}).json()
        instance = client.post("/api/assignments/", json={
            "chore_id": chore["id"],
            "due_date": "2025-06-01",
        }).json()

        resp = client.post(f"/api/assignments/{instance['id']}/complete", json={
            "completed_by": "person.test",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["instance"]["status"] == "completed"
        assert data["xp_awarded"] > 0

    def test_claim_instance(self, client, tmp_db):
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.test', 'Test')")
        tmp_db.commit()

        chore = client.post("/api/chores/", json={"name": "Claimable", "assignment_mode": "claim"}).json()
        instance = client.post("/api/assignments/", json={
            "chore_id": chore["id"],
            "due_date": "2025-06-01",
        }).json()

        resp = client.post(f"/api/assignments/{instance['id']}/claim", json={
            "person_id": "person.test",
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "claimed"
        assert resp.json()["assigned_to"] == "person.test"

    def test_claim_overdue_stays_overdue_no_realert(self, client, tmp_db):
        """Claiming an overdue instance keeps it overdue and does not re-alert the claimer."""
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.test', 'Test')")
        tmp_db.commit()

        chore = client.post("/api/chores/", json={"name": "Claimable", "assignment_mode": "claim"}).json()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'overdue')",
            (chore["id"], yesterday),
        )
        tmp_db.commit()
        instance_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]

        resp = client.post(f"/api/assignments/{instance_id}/claim", json={
            "person_id": "person.test",
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "overdue"
        assert resp.json()["assigned_to"] == "person.test"

        # Next scheduler tick: the claimer must not get an "overdue" push again.
        from scheduler import mark_overdue
        count, targets = mark_overdue()
        assert not [t for t in targets if t["person"] == "person.test" or t["chore_name"] == "Claimable"]

        row = tmp_db.execute(
            "SELECT status, assigned_to FROM chore_instances WHERE id = ?", (instance_id,)
        ).fetchone()
        assert row["status"] == "overdue"
        assert row["assigned_to"] == "person.test"

    @pytest.mark.parametrize("recurrence", [None, ""])
    def test_one_off_chore_keeps_every_manual_instance_overdue(self, client, tmp_db, recurrence):
        """An empty recurrence is a one-off too: every past instance turns overdue."""
        body = {"name": "Fix fence"}
        if recurrence is not None:
            body["recurrence"] = recurrence
        chore = client.post("/api/chores/", json=body).json()
        for days in (3, 2):
            resp = client.post("/api/assignments/", json={
                "chore_id": chore["id"],
                "due_date": (date.today() - timedelta(days=days)).isoformat(),
            })
            assert resp.status_code == 201, resp.text

        from scheduler import mark_overdue
        mark_overdue()

        statuses = [r[0] for r in tmp_db.execute(
            "SELECT status FROM chore_instances WHERE chore_id = ? ORDER BY id", (chore["id"],))]
        assert statuses == ["overdue", "overdue"]


class TestGamification:
    def test_leaderboard(self, client, tmp_db):
        from datetime import date
        this_month = date.today().strftime("%Y-%m")
        tmp_db.execute("INSERT INTO persons (entity_id, name, xp_total, level) VALUES ('person.a', 'Alice', 100, 2)")
        tmp_db.execute("INSERT INTO persons (entity_id, name, xp_total, level) VALUES ('person.b', 'Bob', 50, 1)")
        # Insert a chore so we can create instances
        tmp_db.execute("INSERT INTO chores (name, xp_reward, difficulty, assignment_mode) VALUES ('T', 5, 'easy', 'manual')")
        chore_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status, completed_by, completed_at, xp_awarded) VALUES (?, ?, 'completed', 'person.a', ?, 100)",
            (chore_id, f"{this_month}-01", f"{this_month}-01 10:00:00"),
        )
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status, completed_by, completed_at, xp_awarded) VALUES (?, ?, 'completed', 'person.b', ?, 50)",
            (chore_id, f"{this_month}-01", f"{this_month}-01 11:00:00"),
        )
        tmp_db.commit()

        resp = client.get("/api/gamification/leaderboard")
        assert resp.status_code == 200
        data = resp.json()
        assert data["entries"][0]["name"] == "Alice"
        assert data["entries"][0]["rank"] == 1
        assert data["entries"][0]["xp_month"] == 100
        assert data["entries"][1]["name"] == "Bob"
        assert data["entries"][1]["rank"] == 2
        assert data["entries"][1]["xp_month"] == 50

    def test_badges_list(self, client):
        resp = client.get("/api/gamification/badges")
        assert resp.status_code == 200
        badges = resp.json()
        assert len(badges) > 0
        assert any(b["id"] == "first_chore" for b in badges)


class TestPendingCelebrationsSchema:
    def test_table_exists_after_initialize(self, tmp_db):
        row = tmp_db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pending_celebrations'"
        ).fetchone()
        assert row is not None

    def test_table_columns(self, tmp_db):
        cols = {r["name"] for r in tmp_db.execute(
            "PRAGMA table_info(pending_celebrations)"
        ).fetchall()}
        assert cols == {"id", "person_id", "payload", "created_at", "seen_at"}


class TestPendingCelebrationsWrite:
    def _seed_person_at_threshold(self, tmp_db, xp_total=95, level=1):
        tmp_db.execute(
            "INSERT INTO persons (entity_id, name, xp_total, level) VALUES (?, ?, ?, ?)",
            ("person.lvltest", "LevelTest", xp_total, level),
        )
        tmp_db.commit()

    def _seed_chore_and_instance(self, tmp_db, xp_reward=10):
        tmp_db.execute(
            "INSERT INTO chores (name, xp_reward, difficulty, assignment_mode) VALUES (?, ?, 'medium', 'manual')",
            ("LevelUp Chore", xp_reward),
        )
        chore_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        from datetime import date
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'pending')",
            (chore_id, date.today().isoformat()),
        )
        inst_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        tmp_db.commit()
        return chore_id, inst_id

    def test_levelup_writes_pending_celebration(self, client, tmp_db):
        self._seed_person_at_threshold(tmp_db, xp_total=95, level=1)
        _, inst_id = self._seed_chore_and_instance(tmp_db, xp_reward=10)
        resp = client.post(f"/api/assignments/{inst_id}/complete",
                           json={"completed_by": "person.lvltest"})
        assert resp.status_code == 200
        assert resp.json()["leveled_up"] is True
        rows = tmp_db.execute(
            "SELECT payload FROM pending_celebrations WHERE person_id = ?",
            ("person.lvltest",),
        ).fetchall()
        assert len(rows) == 1
        import json
        payload = json.loads(rows[0]["payload"])
        assert payload["leveled_up"] is True
        assert payload["new_level"] == 2

    def test_no_celebration_when_nothing_earned(self, client, tmp_db):
        self._seed_person_at_threshold(tmp_db, xp_total=0, level=1)
        # Pre-award all existing badges so check_and_award_badges returns nothing new.
        badge_ids = [r[0] for r in tmp_db.execute("SELECT id FROM badges").fetchall()]
        for bid in badge_ids:
            tmp_db.execute(
                "INSERT OR IGNORE INTO person_badges (person_id, badge_id) VALUES (?, ?)",
                ("person.lvltest", bid),
            )
        tmp_db.commit()
        _, inst_id = self._seed_chore_and_instance(tmp_db, xp_reward=5)
        resp = client.post(f"/api/assignments/{inst_id}/complete",
                           json={"completed_by": "person.lvltest"})
        assert resp.status_code == 200
        assert resp.json()["leveled_up"] is False
        rows = tmp_db.execute(
            "SELECT 1 FROM pending_celebrations WHERE person_id = ?",
            ("person.lvltest",),
        ).fetchall()
        assert rows == []


class TestShoppingHook:
    def _seed_basic(self, tmp_db):
        tmp_db.execute(
            "INSERT INTO persons (entity_id, name) VALUES ('person.shopper', 'Shopper')"
        )
        tmp_db.execute(
            "INSERT INTO chores (name, xp_reward, difficulty, assignment_mode) VALUES ('Shopping', 10, 'medium', 'manual')"
        )
        shop_id = tmp_db.execute("SELECT id FROM chores WHERE name='Shopping'").fetchone()["id"]
        tmp_db.execute(
            "INSERT INTO chores (name, xp_reward, difficulty, assignment_mode) VALUES ('Unpack', 5, 'easy', 'manual')"
        )
        scan_id = tmp_db.execute("SELECT id FROM chores WHERE name='Unpack'").fetchone()["id"]
        tmp_db.execute("UPDATE chores SET followup_chore_id = ? WHERE id = ?", (scan_id, shop_id))
        tmp_db.commit()
        return shop_id, scan_id

    def test_hook_creates_instance_when_missing(self, client, tmp_db):
        shop_id, _ = self._seed_basic(tmp_db)
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": shop_id,
            "person": "person.shopper",
            "suppress_followup": False,
        })
        assert resp.status_code == 200
        from datetime import date
        rows = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE chore_id = ? AND due_date = ?",
            (shop_id, date.today().isoformat()),
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["status"] == "completed"
        assert rows[0]["completed_by"] == "person.shopper"

    def test_hook_completes_existing_pending_instance(self, client, tmp_db):
        shop_id, _ = self._seed_basic(tmp_db)
        from datetime import date
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'pending')",
            (shop_id, date.today().isoformat()),
        )
        existing_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        tmp_db.commit()
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": shop_id,
            "person": "person.shopper",
            "suppress_followup": False,
        })
        assert resp.status_code == 200
        row = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE id = ?", (existing_id,)
        ).fetchone()
        assert row["status"] == "completed"
        # Should NOT have created a duplicate
        count = tmp_db.execute(
            "SELECT COUNT(*) FROM chore_instances WHERE chore_id = ? AND due_date = ?",
            (shop_id, date.today().isoformat()),
        ).fetchone()[0]
        assert count == 1

    def test_hook_completes_overdue_instance(self, client, tmp_db):
        shop_id, _ = self._seed_basic(tmp_db)
        from datetime import date, timedelta
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        # Recur daily so the scheduler can resume the chore once the overdue one is cleared
        tmp_db.execute("UPDATE chores SET recurrence = 'daily' WHERE id = ?", (shop_id,))
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'overdue')",
            (shop_id, yesterday),
        )
        overdue_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        tmp_db.commit()
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": shop_id,
            "person": "person.shopper",
            "suppress_followup": False,
        })
        assert resp.status_code == 200
        row = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE id = ?", (overdue_id,)
        ).fetchone()
        assert row["status"] == "completed"
        assert row["completed_by"] == "person.shopper"
        # Should NOT have created a new instance for today
        count = tmp_db.execute(
            "SELECT COUNT(*) FROM chore_instances WHERE chore_id = ? AND due_date = ?",
            (shop_id, date.today().isoformat()),
        ).fetchone()[0]
        assert count == 0
        # With the overdue instance cleared, the scheduler resumes the chore
        import scheduler
        scheduler.generate_instances(days_ahead=3)
        resumed = tmp_db.execute(
            "SELECT COUNT(*) FROM chore_instances "
            "WHERE chore_id = ? AND status = 'pending' AND due_date > ?",
            (shop_id, date.today().isoformat()),
        ).fetchone()[0]
        assert resumed >= 1

    def test_hook_ignores_future_instance(self, client, tmp_db):
        shop_id, _ = self._seed_basic(tmp_db)
        from datetime import date, timedelta
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'pending')",
            (shop_id, tomorrow),
        )
        future_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        tmp_db.commit()
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": shop_id,
            "person": "person.shopper",
            "suppress_followup": False,
        })
        assert resp.status_code == 200
        # The tomorrow instance must be left untouched
        row = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE id = ?", (future_id,)
        ).fetchone()
        assert row["status"] == "pending"
        # Exactly one instance for today, completed
        today_rows = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE chore_id = ? AND due_date = ?",
            (shop_id, date.today().isoformat()),
        ).fetchall()
        assert len(today_rows) == 1
        assert today_rows[0]["status"] == "completed"

    def test_hook_suppress_followup_blocks_spawn(self, client, tmp_db):
        shop_id, scan_id = self._seed_basic(tmp_db)
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": shop_id,
            "person": "person.shopper",
            "suppress_followup": True,
        })
        assert resp.status_code == 200
        followups = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE chore_id = ?", (scan_id,)
        ).fetchall()
        assert followups == []

    def test_hook_spawns_followup_when_not_suppressed(self, client, tmp_db):
        shop_id, scan_id = self._seed_basic(tmp_db)
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": shop_id,
            "person": "person.shopper",
            "suppress_followup": False,
        })
        assert resp.status_code == 200
        followups = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE chore_id = ?", (scan_id,)
        ).fetchall()
        assert len(followups) == 1
        assert followups[0]["status"] == "pending"
        from datetime import date, timedelta
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        assert followups[0]["due_date"] == tomorrow

        # Due tomorrow, but listed today so it can be done right away;
        # an ordinary chore due tomorrow stays out of today's list.
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (?, ?, 'pending')",
            (shop_id, tomorrow),
        )
        tmp_db.commit()
        listed = [i["chore_id"] for i in client.get("/api/assignments/today").json()]
        assert listed == [scan_id]

    def test_hook_unknown_chore_returns_404(self, client, tmp_db):
        tmp_db.execute(
            "INSERT INTO persons (entity_id, name) VALUES ('person.x', 'X')"
        )
        tmp_db.commit()
        resp = client.post("/api/shopping-hook/complete", json={
            "chore_id": 99999,
            "person": "person.x",
            "suppress_followup": False,
        })
        assert resp.status_code == 404


class TestPendingCelebrationsAPI:
    def _seed_person_with_ha_user(self, tmp_db, entity_id="person.cele",
                                  ha_user_id="ha-user-1"):
        tmp_db.execute(
            "INSERT INTO persons (entity_id, name, ha_user_id) VALUES (?, ?, ?)",
            (entity_id, "Cele", ha_user_id),
        )
        tmp_db.commit()

    def _insert_celebration(self, tmp_db, person_id, payload='{"leveled_up":true}',
                            seen_at=None):
        tmp_db.execute(
            "INSERT INTO pending_celebrations (person_id, payload, seen_at) VALUES (?, ?, ?)",
            (person_id, payload, seen_at),
        )
        tmp_db.commit()
        return tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]

    def test_get_returns_unseen_only(self, client, tmp_db):
        self._seed_person_with_ha_user(tmp_db)
        unseen_id = self._insert_celebration(tmp_db, "person.cele")
        self._insert_celebration(tmp_db, "person.cele", seen_at="2025-01-01T00:00:00")
        resp = client.get(
            "/api/persons/me/pending-celebrations",
            headers={"X-Remote-User-Id": "ha-user-1"},
        )
        assert resp.status_code == 200
        rows = resp.json()
        assert len(rows) == 1
        assert rows[0]["id"] == unseen_id

    def test_get_returns_empty_when_no_user_header(self, client, tmp_db):
        self._seed_person_with_ha_user(tmp_db)
        self._insert_celebration(tmp_db, "person.cele")
        resp = client.get("/api/persons/me/pending-celebrations")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_get_payload_is_parsed_as_json(self, client, tmp_db):
        self._seed_person_with_ha_user(tmp_db)
        self._insert_celebration(tmp_db, "person.cele",
                                 payload='{"leveled_up":true,"new_level":5}')
        resp = client.get(
            "/api/persons/me/pending-celebrations",
            headers={"X-Remote-User-Id": "ha-user-1"},
        )
        rows = resp.json()
        assert rows[0]["payload"]["new_level"] == 5

    def test_ack_marks_rows_seen(self, client, tmp_db):
        self._seed_person_with_ha_user(tmp_db)
        c1 = self._insert_celebration(tmp_db, "person.cele")
        c2 = self._insert_celebration(tmp_db, "person.cele")
        resp = client.post(
            "/api/persons/me/pending-celebrations/ack",
            headers={"X-Remote-User-Id": "ha-user-1"},
            json={"ids": [c1, c2]},
        )
        assert resp.status_code == 200
        unseen = tmp_db.execute(
            "SELECT COUNT(*) FROM pending_celebrations WHERE seen_at IS NULL"
        ).fetchone()[0]
        assert unseen == 0

    def test_ack_only_scopes_to_requester(self, client, tmp_db):
        self._seed_person_with_ha_user(tmp_db, "person.cele", "ha-user-1")
        self._seed_person_with_ha_user(tmp_db, "person.other", "ha-user-2")
        my_id = self._insert_celebration(tmp_db, "person.cele")
        other_id = self._insert_celebration(tmp_db, "person.other")
        resp = client.post(
            "/api/persons/me/pending-celebrations/ack",
            headers={"X-Remote-User-Id": "ha-user-1"},
            json={"ids": [my_id, other_id]},
        )
        assert resp.status_code == 200
        # Mine acked, theirs still unseen
        mine = tmp_db.execute(
            "SELECT seen_at FROM pending_celebrations WHERE id = ?", (my_id,)
        ).fetchone()
        theirs = tmp_db.execute(
            "SELECT seen_at FROM pending_celebrations WHERE id = ?", (other_id,)
        ).fetchone()
        assert mine["seen_at"] is not None
        assert theirs["seen_at"] is None


class TestRecentCompletions:
    """GET /api/completions/recent — duplicate-attribution guard lookup."""

    def _seed_completion(self, tmp_db, person, chore_name, minutes_ago):
        from datetime import datetime, timedelta
        tmp_db.execute(
            "INSERT INTO chores (name, xp_reward, difficulty, assignment_mode) VALUES (?, 5, 'easy', 'manual')",
            (chore_name,),
        )
        chore_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        completed_at = (datetime.now() - timedelta(minutes=minutes_ago)).isoformat()
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status, completed_by, completed_at, xp_awarded) "
            "VALUES (?, '2025-01-01', 'completed', ?, ?, 5)",
            (chore_id, person, completed_at),
        )
        tmp_db.commit()
        return chore_id

    def test_empty_when_no_completions(self, client, tmp_db):
        resp = client.get("/api/completions/recent", params={"person": "person.alice"})
        assert resp.status_code == 200
        assert resp.json() == []

    def test_returns_recent_completion(self, client, tmp_db):
        chore_id = self._seed_completion(tmp_db, "person.alice", "Shopping", 20)
        resp = client.get("/api/completions/recent", params={"person": "person.alice"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["chore_id"] == chore_id
        assert data[0]["chore_name"] == "Shopping"
        assert data[0]["minutes_ago"] is not None
        assert 18 <= data[0]["minutes_ago"] <= 22

    def test_excludes_old_completions(self, client, tmp_db):
        self._seed_completion(tmp_db, "person.alice", "Old Chore", 90)
        resp = client.get("/api/completions/recent", params={"person": "person.alice"})
        assert resp.status_code == 200
        assert resp.json() == []

    def test_scoped_to_person(self, client, tmp_db):
        self._seed_completion(tmp_db, "person.bob", "Shopping", 10)
        resp = client.get("/api/completions/recent", params={"person": "person.alice"})
        assert resp.status_code == 200
        assert resp.json() == []

    def test_chore_ids_filter(self, client, tmp_db):
        shop_id = self._seed_completion(tmp_db, "person.alice", "Shopping", 10)
        self._seed_completion(tmp_db, "person.alice", "Dishes", 15)
        resp = client.get(
            "/api/completions/recent",
            params={"person": "person.alice", "chore_ids": str(shop_id)},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["chore_id"] == shop_id

    def test_excludes_non_completed_statuses(self, client, tmp_db):
        from datetime import datetime
        tmp_db.execute(
            "INSERT INTO chores (name, xp_reward, difficulty, assignment_mode) VALUES ('Pending Chore', 5, 'easy', 'manual')"
        )
        chore_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]
        # Status 'pending' but completed_at set — should NOT appear
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status, completed_by, completed_at) "
            "VALUES (?, '2025-01-01', 'pending', 'person.alice', ?)",
            (chore_id, datetime.now().isoformat()),
        )
        tmp_db.commit()
        resp = client.get("/api/completions/recent", params={"person": "person.alice"})
        assert resp.status_code == 200
        assert resp.json() == []


def test_editing_xp_keeps_hand_assigned_instance(client):
    chore = client.post("/api/chores/", json={"name": "Clean garage"}).json()
    due = (date.today() + timedelta(days=2)).isoformat()
    inst = client.post("/api/assignments/", json={
        "chore_id": chore["id"], "due_date": due, "assigned_to": "person.kid"})
    assert inst.status_code in (200, 201), inst.text
    # The edit form always sends the full chore, unchanged mode/rotation included.
    r = client.put(f"/api/chores/{chore['id']}", json={
        "name": "Clean garage", "xp_reward": 15,
        "assignment_mode": chore["assignment_mode"], "rotation_order": None})
    assert r.status_code == 200
    left = client.get("/api/assignments/", params={"status": "pending"}).json()
    assert [i["id"] for i in left] == [inst.json()["id"]]


def test_changing_assignment_mode_clears_pending_instances(client):
    chore = client.post("/api/chores/", json={"name": "Dishes", "assignment_mode": "manual"}).json()
    due = (date.today() + timedelta(days=2)).isoformat()
    inst = client.post("/api/assignments/", json={
        "chore_id": chore["id"], "due_date": due, "assigned_to": "person.kid"})
    assert inst.status_code in (200, 201), inst.text
    r = client.put(f"/api/chores/{chore['id']}", json={
        "assignment_mode": "rotation", "rotation_order": ["person.a", "person.b"]})
    assert r.status_code == 200
    left = client.get("/api/assignments/", params={"status": "pending"}).json()
    assert inst.json()["id"] not in [i["id"] for i in left]


def test_changing_recurrence_replaces_pending_instances(client):
    chore = client.post("/api/chores/", json={"name": "Vacuum", "recurrence": "daily"}).json()
    import scheduler
    scheduler.generate_instances(days_ahead=7)
    r = client.put(f"/api/chores/{chore['id']}", json={
        "name": "Vacuum", "xp_reward": chore["xp_reward"],
        "assignment_mode": chore["assignment_mode"], "rotation_order": None,
        "recurrence": "weekly:sun"})
    assert r.status_code == 200
    pending = [i for i in client.get("/api/assignments/", params={"status": "pending"}).json()
               if i["chore_id"] == chore["id"]]
    assert pending
    assert all(date.fromisoformat(i["due_date"]).weekday() == 6 for i in pending)


def test_editing_unchanged_form_keeps_hand_assigned_instance(client):
    chore = client.post("/api/chores/", json={"name": "Clean garage", "recurrence": "daily"}).json()
    due = (date.today() + timedelta(days=2)).isoformat()
    inst = client.post("/api/assignments/", json={
        "chore_id": chore["id"], "due_date": due, "assigned_to": "person.kid"})
    assert inst.status_code in (200, 201), inst.text
    # The edit form always sends the full chore, unchanged recurrence included.
    r = client.put(f"/api/chores/{chore['id']}", json={
        "name": "Clean garage", "xp_reward": 15,
        "assignment_mode": chore["assignment_mode"], "rotation_order": None,
        "recurrence": "daily"})
    assert r.status_code == 200
    left = client.get("/api/assignments/", params={"status": "pending"}).json()
    assert inst.json()["id"] in [i["id"] for i in left]
