"""Tests for the scheduler module."""

import sys, os, json, time
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date, timedelta
from scheduler import parse_recurrence, should_schedule_on, get_next_assignee


class TestParseRecurrence:
    def test_daily(self):
        assert parse_recurrence("daily") == {"type": "daily"}

    def test_weekly(self):
        result = parse_recurrence("weekly:mon,thu")
        assert result["type"] == "weekly"
        assert "mon" in result["days"]
        assert "thu" in result["days"]

    def test_monthly(self):
        result = parse_recurrence("monthly:1,15")
        assert result["type"] == "monthly"
        assert 1 in result["days_of_month"]
        assert 15 in result["days_of_month"]

    def test_empty(self):
        assert parse_recurrence("")["type"] == "none"
        assert parse_recurrence(None)["type"] == "none"

    def test_every(self):
        result = parse_recurrence("every:3")
        assert result["type"] == "every"
        assert result["interval"] == 3


class TestShouldScheduleOn:
    def test_daily_always_true(self):
        assert should_schedule_on("daily", date(2025, 1, 6)) is True  # Monday
        assert should_schedule_on("daily", date(2025, 1, 11)) is True  # Saturday

    def test_weekly_correct_day(self):
        # 2025-01-06 is a Monday
        assert should_schedule_on("weekly:mon", date(2025, 1, 6)) is True
        assert should_schedule_on("weekly:mon", date(2025, 1, 7)) is False  # Tuesday

    def test_monthly_correct_day(self):
        assert should_schedule_on("monthly:15", date(2025, 1, 15)) is True
        assert should_schedule_on("monthly:15", date(2025, 1, 14)) is False

    def test_none_returns_false(self):
        assert should_schedule_on("", date(2025, 1, 1)) is False

    @pytest.mark.parametrize("parity", ["odd", "even"])
    def test_biweekly_stays_fortnightly_over_new_year(self, parity):
        # 2026 has 53 ISO weeks: week 53 and week 1 are both odd.
        start = date(2026, 11, 1)
        days = [start + timedelta(days=i) for i in range((date(2027, 3, 1) - start).days)]
        due = [d for d in days if should_schedule_on(f"biweekly:{parity}", d)]
        assert all(d.weekday() == 4 for d in due)
        assert {(b - a).days for a, b in zip(due, due[1:])} == {14}
        # Existing chores keep their Fridays up to the year end.
        assert should_schedule_on(f"biweekly:{parity}", date(2026, 12, 18)) is (parity == "odd")
        assert should_schedule_on(f"biweekly:{parity}", date(2026, 12, 25)) is (parity == "even")
        assert should_schedule_on(f"biweekly:{parity}", date(2027, 1, 1)) is (parity == "odd")
        assert should_schedule_on(f"biweekly:{parity}", date(2027, 1, 8)) is (parity == "even")

    def test_biweekly_matches_iso_parity_before_2027(self):
        d = date(2024, 1, 5)  # first Friday of ISO 2024
        while d <= date(2026, 12, 31):
            iso_odd = d.isocalendar()[1] % 2 == 1
            assert should_schedule_on("biweekly:odd", d) is iso_odd
            assert should_schedule_on("biweekly:even", d) is not iso_odd
            d += timedelta(days=7)

    def test_every_with_anchor_respects_interval(self):
        anchor = date(2026, 1, 1)
        assert should_schedule_on("every:2", anchor, anchor) is True
        assert should_schedule_on("every:2", anchor + timedelta(days=1), anchor) is False
        assert should_schedule_on("every:2", anchor + timedelta(days=2), anchor) is True
        assert should_schedule_on("every:2", anchor - timedelta(days=1), anchor) is False
        # Without an anchor, the old behaviour remains: schedule on every date.
        assert should_schedule_on("every:2", anchor) is True


class TestGetNextAssignee:
    def test_first_assignment(self, tmp_db):
        order = ["person.alice", "person.bob", "person.charlie"]
        result = get_next_assignee(999, order)
        assert result == "person.alice"

    def test_rotation(self, tmp_db):
        order = ["person.alice", "person.bob", "person.charlie"]
        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)
               VALUES (1, '2025-01-01', 'person.alice', 'completed')"""
        )
        tmp_db.commit()
        result = get_next_assignee(1, order)
        assert result == "person.bob"

    def test_rotation_wraps(self, tmp_db):
        order = ["person.alice", "person.bob"]
        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)
               VALUES (1, '2025-01-01', 'person.bob', 'completed')"""
        )
        tmp_db.commit()
        result = get_next_assignee(1, order)
        assert result == "person.alice"

    def test_empty_rotation(self):
        result = get_next_assignee(1, [])
        assert result is None


class TestGenerateInstances:
    def test_generates_daily_instances(self, tmp_db):
        from scheduler import generate_instances

        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active)
               VALUES (1, 'Daily Clean', 'daily', 1)"""
        )
        tmp_db.commit()

        count = generate_instances(days_ahead=3)
        assert count == 3

        rows = tmp_db.execute("SELECT * FROM chore_instances WHERE chore_id = 1").fetchall()
        assert len(rows) == 3

    def test_skips_existing_instances(self, tmp_db):
        from scheduler import generate_instances
        from datetime import date as d

        today = d.today().isoformat()
        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active)
               VALUES (1, 'Daily Clean', 'daily', 1)"""
        )
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, status)
               VALUES (1, ?, 'pending')""",
            (today,),
        )
        tmp_db.commit()

        count = generate_instances(days_ahead=3)
        assert count == 2  # Today already exists

    def test_every_n_days_generates_instances_every_n_days(self, tmp_db):
        from scheduler import generate_instances

        today = date.today()
        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active, created_at)
               VALUES (1, 'Water plants', 'every:3', 1, ?)""",
            (f"{today.isoformat()} 08:00:00",),
        )
        tmp_db.commit()

        count = generate_instances(days_ahead=7)
        assert count == 3  # today, today+3, today+6 — not all seven days

        rows = tmp_db.execute(
            "SELECT due_date FROM chore_instances WHERE chore_id = 1 ORDER BY due_date"
        ).fetchall()
        dates = [row["due_date"] for row in rows]
        assert dates == [
            today.isoformat(),
            (today + timedelta(days=3)).isoformat(),
            (today + timedelta(days=6)).isoformat(),
        ]

    def test_every_n_days_anchor_uses_local_date(self, tmp_db):
        from scheduler import generate_instances
        from datetime import datetime, time as dt_time

        old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "UTC-14"  # POSIX: 14 h ahead of UTC
        time.tzset()
        try:
            today = date.today()
            # created_at is stored in UTC: 00:30 local today is yesterday in UTC.
            created_at = (
                datetime.combine(today, dt_time(0, 30)) - timedelta(hours=14)
            ).strftime("%Y-%m-%d %H:%M:%S")
            tmp_db.execute(
                """INSERT INTO chores (id, name, recurrence, active, created_at)
                   VALUES (1, 'Water plants', 'every:2', 1, ?)""",
                (created_at,),
            )
            tmp_db.commit()

            generate_instances(days_ahead=4)

            rows = tmp_db.execute(
                "SELECT due_date FROM chore_instances WHERE chore_id = 1 ORDER BY due_date"
            ).fetchall()
            dates = [row["due_date"] for row in rows]
            assert dates == [
                today.isoformat(),
                (today + timedelta(days=2)).isoformat(),
            ]
        finally:
            if old_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old_tz
            time.tzset()

    def test_rotation_advances_across_days(self, tmp_db):
        from scheduler import generate_instances

        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active, assignment_mode, rotation_order)
               VALUES (1, 'Rotation Chore', 'daily', 1, 'rotation', '["person.alice", "person.bob"]')"""
        )
        tmp_db.commit()

        count = generate_instances(days_ahead=4)
        assert count == 4

        rows = tmp_db.execute(
            "SELECT due_date, assigned_to FROM chore_instances WHERE chore_id = 1 ORDER BY due_date"
        ).fetchall()
        assignees = [r["assigned_to"] for r in rows]
        assert assignees == ["person.alice", "person.bob", "person.alice", "person.bob"]

    def test_biweekly_drops_instances_made_ahead_on_wrong_friday(self, tmp_db, monkeypatch):
        """0.21.3 put odd chores on Fri 8 Jan 2027 and even ones on 15 Jan (ISO weeks 1, 2)."""
        import scheduler

        class FakeDate(date):
            @classmethod
            def today(cls):
                return cls(2027, 1, 5)

        monkeypatch.setattr(scheduler, "date", FakeDate)
        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active, assignment_mode, rotation_order)
               VALUES (1, 'Odd', 'biweekly:odd', 1, 'rotation', '["person.a", "person.b"]')"""
        )
        tmp_db.execute("INSERT INTO chores (id, name, recurrence, active) VALUES (2, 'Even', 'biweekly:even', 1)")
        tmp_db.executemany(
            "INSERT INTO chore_instances (chore_id, due_date, assigned_to, status) VALUES (?, ?, ?, ?)",
            [
                (1, "2027-01-01", "person.a", "completed"),
                (1, "2027-01-08", "person.b", "pending"),   # stale
                (2, "2026-12-25", None, "completed"),
                (2, "2027-01-15", None, "pending"),         # stale
            ],
        )
        # A stale one somebody already ticked a task on stays.
        tmp_db.execute(
            "INSERT INTO chores (id, name, recurrence, active, subtasks) "
            "VALUES (3, 'Ticked', 'biweekly:odd', 1, '[\"a\", \"b\"]')"
        )
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, status, subtasks_done) "
            "VALUES (3, '2027-01-08', 'pending', '{\"a\": \"person.a\"}')"
        )
        tmp_db.commit()

        scheduler.generate_instances(days_ahead=11)

        rows = tmp_db.execute(
            "SELECT chore_id, due_date, assigned_to, status FROM chore_instances ORDER BY chore_id, due_date"
        ).fetchall()
        assert [tuple(r) for r in rows] == [
            (1, "2027-01-01", "person.a", "completed"),
            (1, "2027-01-15", "person.b", "pending"),
            (2, "2026-12-25", None, "completed"),
            (2, "2027-01-08", None, "pending"),
            (3, "2027-01-08", None, "pending"),
            (3, "2027-01-15", None, "pending"),
        ]

    @pytest.mark.parametrize("recurrence,people", [("daily", 4), ("weekly:mon,wed,fri", 3)])
    def test_rotation_round_robin_over_weeks(self, tmp_db, monkeypatch, recurrence, people):
        """Run the scheduler daily for four weeks; turns must go strictly round-robin."""
        import json
        import scheduler

        class FakeDate(date):
            current = date(2026, 11, 2)

            @classmethod
            def today(cls):
                return cls.current

        monkeypatch.setattr(scheduler, "date", FakeDate)
        order = [f"person.p{i}" for i in range(people)]
        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active, assignment_mode, rotation_order)
               VALUES (1, 'Rotation Chore', ?, 1, 'rotation', ?)""",
            (recurrence, json.dumps(order)),
        )
        tmp_db.commit()

        for day in range(28):
            FakeDate.current = date(2026, 11, 2) + timedelta(days=day)
            scheduler.generate_instances(days_ahead=7)
            scheduler.mark_overdue()
            tmp_db.execute(
                "UPDATE chore_instances SET status = 'completed' WHERE due_date = ? AND status = 'pending'",
                (FakeDate.current.isoformat(),),
            )
            tmp_db.commit()

        rows = tmp_db.execute(
            "SELECT assigned_to FROM chore_instances WHERE chore_id = 1 ORDER BY due_date"
        ).fetchall()
        assignees = [r["assigned_to"] for r in rows]
        assert assignees == [order[i % people] for i in range(len(assignees))]

    def test_purges_overdue_on_subsequent_scheduler_runs(self, tmp_db):
        """No new pending instance is created while an overdue one exists."""
        from scheduler import generate_instances
        from datetime import date, timedelta

        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active)
               VALUES (1, 'Daily Clean', 'daily', 1)"""
        )
        # Simulate an instance that was created yesterday and is now overdue
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, status)
               VALUES (1, ?, 'overdue')""",
            (yesterday,),
        )
        tmp_db.commit()

        generate_instances(days_ahead=3)

        # Yesterday's overdue instance must still be there
        stale = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE chore_id = 1 AND due_date = ?",
            (yesterday,),
        ).fetchone()
        assert stale is not None
        assert stale["status"] == "overdue"

        # No new pending instances should have been created
        pending = tmp_db.execute(
            "SELECT * FROM chore_instances WHERE chore_id = 1 AND status = 'pending'"
        ).fetchall()
        assert len(pending) == 0

    def test_undone_chore_turns_overdue_after_midnight(self, tmp_db, monkeypatch):
        """The loop runs generate_instances() before mark_overdue(): yesterday's
        undone pending instance must survive that and become overdue."""
        import scheduler

        class FakeDate(date):
            current = date(2026, 12, 24)

            @classmethod
            def today(cls):
                return cls.current

        monkeypatch.setattr(scheduler, "date", FakeDate)
        tmp_db.execute(
            "INSERT INTO chores (id, name, recurrence, active) VALUES (1, 'Dishes', 'daily', 1)"
        )
        tmp_db.commit()

        scheduler.generate_instances(days_ahead=7)
        scheduler.mark_overdue()
        # Nobody does the dishes. First tick after midnight:
        FakeDate.current = date(2026, 12, 25)
        scheduler.generate_instances(days_ahead=7)
        count, _ = scheduler.mark_overdue()

        assert count == 1
        row = tmp_db.execute(
            "SELECT status FROM chore_instances WHERE chore_id = 1 AND due_date = '2026-12-24'"
        ).fetchone()
        assert row is not None and row["status"] == "overdue"
        # And, as with any overdue instance, no new one is added at the far end.
        assert tmp_db.execute(
            "SELECT 1 FROM chore_instances WHERE chore_id = 1 AND due_date = '2026-12-31'"
        ).fetchone() is None

    def test_missed_chore_keeps_one_overdue_copy(self, tmp_db, monkeypatch):
        """Instances exist a week ahead, so each night another one ages. A missed
        daily chore must stay one overdue tile, buzzing phones only the first night."""
        import scheduler

        class FakeDate(date):
            current = date(2026, 12, 21)

            @classmethod
            def today(cls):
                return cls.current

        monkeypatch.setattr(scheduler, "date", FakeDate)
        tmp_db.execute(
            "INSERT INTO chores (id, name, recurrence, active) VALUES (1, 'Dishes', 'daily', 1)"
        )
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.a', 'A')")
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.b', 'B')")
        tmp_db.commit()
        scheduler.generate_instances(days_ahead=7)
        scheduler.mark_overdue()

        pushes = []
        for day in range(1, 5):
            FakeDate.current = date(2026, 12, 21) + timedelta(days=day)
            scheduler.generate_instances(days_ahead=7)
            _, targets = scheduler.mark_overdue()
            pushes.append(sorted(t["person"] for t in targets))

        assert pushes == [["person.a", "person.b"], [], [], []]
        overdue = tmp_db.execute(
            "SELECT due_date FROM chore_instances WHERE chore_id = 1 AND status = 'overdue'"
        ).fetchall()
        assert [r["due_date"] for r in overdue] == ["2026-12-21"]
        assert tmp_db.execute(
            "SELECT 1 FROM chore_instances WHERE chore_id = 1 AND status IN ('pending', 'claimed')"
            " AND due_date < '2026-12-25'"
        ).fetchone() is None

    def test_existing_overdue_copies_collapse_to_oldest(self, tmp_db):
        """Copies piled up by 0.15.7 are reduced to the oldest one."""
        from scheduler import mark_overdue

        tmp_db.execute(
            "INSERT INTO chores (id, name, recurrence, active) VALUES (1, 'Dishes', 'daily', 1)"
        )
        for d in ("2020-01-03", "2020-01-01", "2020-01-02"):
            tmp_db.execute(
                "INSERT INTO chore_instances (chore_id, due_date, status) VALUES (1, ?, 'overdue')",
                (d,),
            )
        tmp_db.commit()

        count, targets = mark_overdue()

        assert (count, targets) == (0, [])
        rows = tmp_db.execute(
            "SELECT due_date, status FROM chore_instances ORDER BY due_date"
        ).fetchall()
        assert [(r["due_date"], r["status"]) for r in rows] == [
            ("2020-01-01", "overdue"), ("2020-01-02", "skipped"), ("2020-01-03", "skipped"),
        ]

    def test_one_off_chore_instances_all_turn_overdue(self, tmp_db):
        """A chore without a schedule only has instances someone made by hand."""
        from scheduler import mark_overdue

        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Windows')")
        tmp_db.execute(
            "INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)"
            " VALUES (1, '2020-01-01', 'person.a', 'pending'), (1, '2020-01-01', 'person.b', 'pending')"
        )
        tmp_db.commit()

        count, targets = mark_overdue()

        assert count == 2
        assert sorted(t["person"] for t in targets) == ["person.a", "person.b"]

    def test_invalid_recurrence_does_not_stop_other_chores(self, tmp_db, caplog):
        """A bad stored rule (legacy row) must not break scheduling for the rest."""
        import logging
        from scheduler import generate_instances

        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active)
               VALUES (1, 'Broken Rule', 'monthly:first', 1)"""
        )
        tmp_db.execute(
            """INSERT INTO chores (id, name, recurrence, active)
               VALUES (2, 'Daily Clean', 'daily', 1)"""
        )
        tmp_db.commit()

        with caplog.at_level(logging.WARNING, logger="scheduler"):
            count = generate_instances(days_ahead=3)

        # The daily chore must still get all three instances
        assert count == 3
        rows = tmp_db.execute(
            "SELECT chore_id, COUNT(*) AS n FROM chore_instances GROUP BY chore_id"
        ).fetchall()
        by_chore = {r["chore_id"]: r["n"] for r in rows}
        assert by_chore.get(1, 0) == 0  # broken chore scheduled nothing
        assert by_chore.get(2, 0) == 3

        # The skip is logged with the chore's name, id and rule
        skipped = [r for r in caplog.records
                   if "Broken Rule" in r.getMessage() and "monthly:first" in r.getMessage()]
        assert skipped, f"expected a warning naming the broken chore, got: {[r.getMessage() for r in caplog.records]}"


class TestMarkOverdue:
    def test_marks_past_due(self, tmp_db):
        from scheduler import mark_overdue

        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, status)
               VALUES (1, '2020-01-01', 'pending')"""
        )
        tmp_db.commit()

        count, targets = mark_overdue()
        assert count == 1
        # No assigned_to, so no notification targets
        assert len(targets) == 0

        row = tmp_db.execute("SELECT status FROM chore_instances WHERE chore_id = 1").fetchone()
        assert row["status"] == "overdue"

    def test_marks_overdue_with_notification_target(self, tmp_db):
        from scheduler import mark_overdue

        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Dishes')")
        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.alice', 'Alice')")
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, status, assigned_to)
               VALUES (1, '2020-01-01', 'pending', 'person.alice')"""
        )
        tmp_db.commit()

        count, targets = mark_overdue()
        assert count == 1
        assert len(targets) == 1
        assert targets[0]["person"] == "person.alice"
        assert targets[0]["chore_name"] == "Dishes"


class TestStreakAtRisk:
    def test_returns_at_risk_persons(self, tmp_db):
        from scheduler import get_streak_at_risk_persons

        yesterday = (date.today() - timedelta(days=1)).isoformat()
        tmp_db.execute(
            """INSERT INTO persons (entity_id, name, current_streak, last_completion_date)
               VALUES ('person.alice', 'Alice', 5, ?)""",
            (yesterday,),
        )
        tmp_db.commit()

        at_risk = get_streak_at_risk_persons()
        assert len(at_risk) == 1
        assert at_risk[0]["entity_id"] == "person.alice"
        assert at_risk[0]["streak"] == 5

    def test_excludes_zero_streak(self, tmp_db):
        from scheduler import get_streak_at_risk_persons

        tmp_db.execute(
            "INSERT INTO persons (entity_id, name, current_streak) VALUES ('person.bob', 'Bob', 0)"
        )
        tmp_db.commit()
        assert len(get_streak_at_risk_persons()) == 0

    def test_excludes_completed_today(self, tmp_db):
        from scheduler import get_streak_at_risk_persons

        today = date.today().isoformat()
        tmp_db.execute(
            """INSERT INTO persons (entity_id, name, current_streak, last_completion_date)
               VALUES ('person.alice', 'Alice', 5, ?)""",
            (today,),
        )
        tmp_db.commit()
        assert len(get_streak_at_risk_persons()) == 0


class TestWeeklySummary:
    def test_returns_summary_for_persons(self, tmp_db):
        from scheduler import get_weekly_summary_data

        tmp_db.execute(
            "INSERT INTO persons (entity_id, name, xp_total) VALUES ('person.alice', 'Alice', 100)"
        )
        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, completed_by, status, completed_at, xp_awarded)
               VALUES (1, ?, 'person.alice', 'completed', ?, 10)""",
            ((date.today() - timedelta(days=1)).isoformat(), date.today().isoformat()),
        )
        tmp_db.commit()

        summaries = get_weekly_summary_data()
        assert len(summaries) == 1
        assert summaries[0]["completed"] == 1
        assert summaries[0]["xp_earned"] == 10

    def test_today_completion_does_not_hide_missed_chore(self, tmp_db):
        from scheduler import get_weekly_summary_data

        tmp_db.execute(
            "INSERT INTO persons (entity_id, name) VALUES ('person.a', 'A')"
        )
        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")

        three_days_ago = (date.today() - timedelta(days=3)).isoformat()
        two_days_ago = (date.today() - timedelta(days=2)).isoformat()
        today = date.today().isoformat()

        # Completed last week.
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status, completed_by, completed_at)
               VALUES (1, ?, 'person.a', 'completed', 'person.a', ?)""",
            (three_days_ago, three_days_ago + " 10:00:00"),
        )
        # Missed.
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)
               VALUES (1, ?, 'person.a', 'overdue')""",
            (two_days_ago,),
        )
        # Done this morning — must not count as a completion in the summary window.
        tmp_db.execute(
            """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status, completed_by, completed_at)
               VALUES (1, ?, 'person.a', 'completed', 'person.a', ?)""",
            (today, date.today().isoformat() + " 08:00:00"),
        )
        tmp_db.commit()

        summaries = get_weekly_summary_data()
        assert len(summaries) == 1
        assert summaries[0]["completed"] == 1
        assert summaries[0]["total"] == 2

    def test_total_excludes_upcoming_instances(self, tmp_db):
        from scheduler import generate_instances, get_weekly_summary_data

        tmp_db.execute(
            "INSERT INTO persons (entity_id, name) VALUES ('person.alice', 'Alice')"
        )
        tmp_db.execute(
            """INSERT INTO chores (name, recurrence, assignment_mode, rotation_order, active)
               VALUES ('Dishes', 'daily', 'rotation', ?, 1)""",
            (json.dumps(["person.alice"]),),
        )
        chore_id = tmp_db.execute("SELECT last_insert_rowid()").fetchone()[0]

        # Alice completed the chore on each of the last 7 days.
        for i in range(1, 8):
            d = (date.today() - timedelta(days=i)).isoformat()
            tmp_db.execute(
                """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status, completed_by, completed_at, xp_awarded)
                   VALUES (?, ?, 'person.alice', 'completed', 'person.alice', ?, 10)""",
                (chore_id, d, d + "T18:00:00"),
            )
        tmp_db.commit()

        generate_instances(days_ahead=7)

        summaries = get_weekly_summary_data()
        assert len(summaries) == 1
        assert summaries[0]["completed"] == 7
        assert summaries[0]["total"] == 7


class TestPerfectWeek:
    def test_perfect_week_true(self, tmp_db):
        from scheduler import check_perfect_week

        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.alice', 'Alice')")
        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")

        for i in range(1, 8):
            d = (date.today() - timedelta(days=i)).isoformat()
            tmp_db.execute(
                """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status, completed_by)
                   VALUES (1, ?, 'person.alice', 'completed', 'person.alice')""",
                (d,),
            )
        tmp_db.commit()

        assert check_perfect_week("person.alice") is True

    def test_perfect_week_false_with_missed(self, tmp_db):
        from scheduler import check_perfect_week

        tmp_db.execute("INSERT INTO persons (entity_id, name) VALUES ('person.alice', 'Alice')")
        tmp_db.execute("INSERT INTO chores (id, name) VALUES (1, 'Test')")

        for i in range(1, 8):
            d = (date.today() - timedelta(days=i)).isoformat()
            status = "completed" if i <= 5 else "pending"
            tmp_db.execute(
                """INSERT INTO chore_instances (chore_id, due_date, assigned_to, status)
                   VALUES (1, ?, 'person.alice', ?)""",
                (d, status),
            )
        tmp_db.commit()

        assert check_perfect_week("person.alice") is False
