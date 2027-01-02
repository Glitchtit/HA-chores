"""Chores – Pydantic request/response models."""

from __future__ import annotations
import json
from pydantic import BaseModel, Field, field_validator
from typing import Literal, Optional

Category = Literal["dishes", "laundry", "cleaning", "trash", "cooking", "upkeep", "other"]
Difficulty = Literal["easy", "medium", "hard"]
AssignmentMode = Literal["manual", "rotation", "claim"]


def _invalid_recurrence(value) -> ValueError:
    return ValueError(
        f"Invalid recurrence '{value}'. Use daily, weekly:mon,thu, "
        "biweekly:even|odd, monthly:1,15, or leave blank for one-off."
    )


def validate_recurrence(value):
    """Validate a recurrence rule, returning it unchanged.

    Accepts exactly:
      None or ""              → one-off, returned as is
      "daily"                 → every day
      "weekly:mon,thu"        → listed weekdays (mon..sun, at least one)
      "biweekly:even"|"odd"   → every other Friday, alternating
      "monthly:1,15"          → listed days of month (1..31, at least one)
      "every:N"               → every N days, N >= 1

    Case-insensitive, whitespace around items allowed (matching
    parse_recurrence's leniency). Anything else raises ValueError.
    """
    if value is None or value == "":
        return value

    rule = str(value).strip().lower()
    if rule == "daily":
        return value

    if ":" not in rule:
        raise _invalid_recurrence(value)

    rtype, _, payload = rule.partition(":")
    rtype = rtype.strip()
    payload = payload.strip()

    if rtype == "weekly":
        valid_days = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
        days = [d.strip() for d in payload.split(",")]
        if not days or any(d not in valid_days for d in days):
            raise _invalid_recurrence(value)
        return value

    if rtype == "biweekly":
        if payload not in ("even", "odd"):
            raise _invalid_recurrence(value)
        return value

    if rtype == "monthly":
        for d in [d.strip() for d in payload.split(",")]:
            if not d.isdigit() or not 1 <= int(d) <= 31:
                raise _invalid_recurrence(value)
        return value

    if rtype == "every":
        if not payload.isdigit() or int(payload) < 1:
            raise _invalid_recurrence(value)
        return value

    raise _invalid_recurrence(value)


MAX_SUBTASKS = 20
MAX_SUBTASK_LENGTH = 100


class Subtask(BaseModel):
    name: str
    person: Optional[str] = None  # None: whoever has the chore


def clean_subtasks(value):
    """Trim the task names and drop blanks and duplicates, keeping the order.

    Ticks are kept by name, so one name for two people would lose a task:
    that is refused instead.
    """
    tasks = {}
    for item in value or []:
        task = Subtask(name=item) if isinstance(item, str) else item
        name = task.name.strip()
        if not name:
            continue
        person = task.person or None
        if name in tasks and tasks[name].person != person:
            raise ValueError(f'Each task needs its own name: "{name}" is there twice.')
        tasks.setdefault(name, Subtask(name=name, person=person))
    if len(tasks) > MAX_SUBTASKS:
        raise ValueError(f"A chore can have at most {MAX_SUBTASKS} smaller tasks.")
    if any(len(n) > MAX_SUBTASK_LENGTH for n in tasks):
        raise ValueError(f"A smaller task can be at most {MAX_SUBTASK_LENGTH} characters.")
    return list(tasks.values())


def read_subtasks(stored: str | None) -> list[dict]:
    """A chore's tasks as [{name, person}]; 0.20.0 stored bare names."""
    return [{"name": t, "person": None} if isinstance(t, str) else t
            for t in json.loads(stored or "[]")]


def read_ticks(stored: str | None) -> dict:
    """An occurrence's ticks as {name: who ticked it}; 0.20.0 stored a list of names."""
    ticks = json.loads(stored or "{}")
    return dict.fromkeys(ticks) if isinstance(ticks, list) else ticks


# ── Chore definitions ────────────────────────────────────────────────────────

class ChoreCreate(BaseModel):
    name: str
    description: str = ""
    icon: str = "🧹"
    xp_reward: int = 10
    difficulty: Difficulty = "medium"
    category: Category = "other"
    recurrence: Optional[str] = None
    estimated_minutes: Optional[int] = None
    assignment_mode: AssignmentMode = "manual"
    rotation_order: Optional[list[str]] = None
    followup_chore_id: Optional[int] = None
    subtasks: Optional[list[Subtask | str]] = None

    @field_validator("recurrence")
    @classmethod
    def _validate_recurrence(cls, value):
        return validate_recurrence(value)

    @field_validator("subtasks")
    @classmethod
    def _clean_subtasks(cls, value):
        return clean_subtasks(value)


class ChoreUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None
    xp_reward: Optional[int] = None
    difficulty: Optional[Difficulty] = None
    category: Optional[Category] = None
    recurrence: Optional[str] = None
    estimated_minutes: Optional[int] = None
    assignment_mode: Optional[AssignmentMode] = None
    rotation_order: Optional[list[str]] = None
    active: Optional[bool] = None
    followup_chore_id: Optional[int] = None
    subtasks: Optional[list[Subtask | str]] = None

    @field_validator("recurrence")
    @classmethod
    def _validate_recurrence(cls, value):
        return validate_recurrence(value)

    @field_validator("subtasks")
    @classmethod
    def _clean_subtasks(cls, value):
        return clean_subtasks(value)


class Chore(BaseModel):
    id: int
    name: str
    description: str
    icon: str
    xp_reward: int
    difficulty: str
    category: Category = "other"
    recurrence: Optional[str]
    estimated_minutes: Optional[int]
    assignment_mode: str
    rotation_order: Optional[list[str]]
    active: bool
    followup_chore_id: Optional[int]
    subtasks: list[Subtask] = []
    created_at: str
    updated_at: str


# ── Chore instances ──────────────────────────────────────────────────────────

class InstanceCreate(BaseModel):
    chore_id: int
    due_date: str
    assigned_to: Optional[str] = None
    created_by: Optional[str] = None


class SubtaskTick(BaseModel):
    name: str
    done: bool
    person_id: Optional[str] = None


class InstanceSubtask(Subtask):
    done: bool
    done_by: Optional[str] = None


class HelperShare(BaseModel):
    person_id: str
    name: str
    xp: int


class InstanceComplete(BaseModel):
    completed_by: str
    notes: str = ""
    # The instance only exists to log this completion: undo deletes it.
    remove_on_undo: bool = False
    # The app shows the pop-ups from this response, so no replay row is kept.
    shown_in_app: bool = False


class InstanceUndo(BaseModel):
    remove_instance: bool = False


class InstanceClaim(BaseModel):
    person_id: str
    assigned_by: Optional[str] = None


class ChoreInstance(BaseModel):
    id: int
    chore_id: int
    due_date: str
    assigned_to: Optional[str]
    status: str
    completed_at: Optional[str]
    completed_by: Optional[str]
    xp_awarded: int
    notes: str
    created_at: str
    created_by: Optional[str] = None
    chore_name: Optional[str] = None
    chore_icon: Optional[str] = None
    chore_difficulty: Optional[str] = None
    chore_assignment_mode: Optional[str] = None
    chore_xp_reward: Optional[int] = None
    subtasks: list[InstanceSubtask] = []
    can_undo: bool = False  # completed with an undo snapshot (0.8.15+)


# ── Persons ──────────────────────────────────────────────────────────────────

class Person(BaseModel):
    entity_id: str
    name: str
    xp_total: int = 0
    level: int = 1
    current_streak: int = 0
    longest_streak: int = 0
    last_completion_date: Optional[str] = None
    avatar_url: str = ""
    tokens: int = 0  # v0.4.3: cosmetic-shop currency
    class_id: str = ""  # v0.4.4: skill specialization
    pet_design: str = ""  # the person's colour in the UI; only filled in by the persons list


class PersonStats(Person):
    rank: int = 0
    badges: list[BadgeEarned] = []
    completions_count: int = 0


# ── Badges ───────────────────────────────────────────────────────────────────

class Badge(BaseModel):
    id: str
    name: str
    description: str
    icon: str
    condition_type: str
    condition_value: int
    hidden: int = 0
    condition_extra: str = ""


class BadgeEarned(BaseModel):
    id: str
    name: str
    icon: str
    earned_at: str


class BadgeResult(BaseModel):
    """Minimal badge info returned in a complete response."""
    id: str
    name: str
    description: str = ""
    icon: str


class PowerUp(BaseModel):
    id: int
    person_id: str
    powerup_type: str
    name: str
    icon: str
    description: str
    applies_to: Optional[str]
    multiplier: float
    uses_remaining: int
    expires_at: Optional[str]
    created_at: str


class CompleteResult(BaseModel):
    """Enriched response from POST /assignments/{id}/complete."""
    instance: ChoreInstance
    xp_awarded: int
    helpers: list[HelperShare] = []
    leveled_up: bool
    old_level: int
    new_level: int
    new_streak: int
    new_badges: list[BadgeResult]
    powerup_consumed: Optional[PowerUp] = None
    powerup_earned: Optional[PowerUp] = None
    followup_triggered: bool = False
    followup_name: Optional[str] = None
    pet_happiness: Optional[int] = None
    pet_delta: Optional[int] = None
    pet_evolved: bool = False
    pet_stage: Optional[str] = None
    class_pick_prompt: bool = False
    boss_defeated: Optional[dict] = None


class PersonBadgeStatus(BaseModel):
    badge: Badge
    earned: bool
    earned_at: Optional[str] = None


# ── Gamification ─────────────────────────────────────────────────────────────

class LeaderboardEntry(BaseModel):
    entity_id: str
    name: str
    avatar_url: str
    xp_total: int
    xp_month: int
    level: int
    current_streak: int
    rank: int
    badges_count: int


class Leaderboard(BaseModel):
    entries: list[LeaderboardEntry]
    period: str  # "YYYY-MM" for monthly


class MonthEndEntry(BaseModel):
    entity_id: str
    name: str
    avatar_url: str
    xp_month: int
    rank: int


class MonthEndCheck(BaseModel):
    pending: bool
    month: str         # "YYYY-MM" or ""
    month_name: str    # "April 2026" or ""
    entries: list[MonthEndEntry]


# ── Pending celebrations ─────────────────────────────────────────────────────

class PendingCelebration(BaseModel):
    id: int
    payload: dict
    created_at: str


class CelebrationAckBody(BaseModel):
    ids: list[int]


# ── Shopping hook ────────────────────────────────────────────────────────────

class HookCompleteBody(BaseModel):
    chore_id: int
    person: str
    suppress_followup: bool = False
    notes: str = ""


# ── Config ───────────────────────────────────────────────────────────────────

class ConfigEntry(BaseModel):
    key: str
    value: str


# ── Health ───────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = ""
    db_tables: int = 0


# Fix forward reference
PersonStats.model_rebuild()
