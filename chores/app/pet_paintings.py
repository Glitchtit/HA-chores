"""Paintings the pets make. No AI here: pet_brain.py asks the model for crayon
strokes, this module checks them, stores them and turns them into an SVG. The
model only ever picks from these shapes, with a colour and numbers.

A pet gets better by painting: each LEVEL allows more strokes and a steadier hand.
"""

import math
import re
import sqlite3
from collections import Counter
from html import escape
from typing import NamedTuple

# The AI gives colours as #rrggbb: from a list of names it could not say "amber" or
# "dark brown", was forced into "white" or "dark green", and painted all of it in that.
_COLOUR = re.compile(r"#[0-9a-f]{6}")
# Names in the paintings of 0.17.0
COLOURS = {
    "red": "#e23b3b", "orange": "#f58a1f", "yellow": "#ffd23f", "green": "#4caf50",
    "dark green": "#2e7031", "light blue": "#8fd3f4", "blue": "#2f6fde", "purple": "#8e4ec6",
    "pink": "#f79ac0", "brown": "#8b5a2b", "black": "#2b2b2b", "grey": "#9aa0a6", "white": "#fffdf5",
}
PAPER = "#fffdf5"
MAX_POINTS = 12
GRID = 20                # the painting is checked on a GRID x GRID raster
MIN_PAINTED = 0.03       # share of it that must stand out from the rest
STANDS_OUT = 60          # difference in red, green and blue together
WALL_KEY = "house_painting"
FLOOR_SHOWN = 8          # the rest shows up as these are picked up


class Level(NamedTuple):
    after: int           # paintings made before this one
    name: str
    strokes: tuple[int, int]
    wobble: float
    how: str


LEVELS = (
    Level(0, "First scribbles", (3, 6), 7,
          "You have hardly painted before: only the one main thing, big and very simple, no background."),
    Level(3, "Finding shapes", (6, 10), 5,
          "You are learning: the main thing with its most important parts, and the ground or the sky."),
    Level(8, "Steady paws", (10, 16), 3.5,
          "You are getting good: a background, the main thing with its details, and something next to it."),
    Level(20, "Little artist", (16, 25), 2.5,
          "You are a practised painter: a full scene with a background, many small details and"
          " decorations, and light and dark colours side by side."),
)


def level(made: int) -> Level:
    return [lv for lv in LEVELS if made >= lv.after][-1]


def made(conn: sqlite3.Connection, person_id: str) -> int:
    return conn.execute("SELECT COUNT(*) FROM pet_paintings WHERE person_id = ?",
                        (person_id,)).fetchone()[0]


# ── From the AI ───────────────────────────────────────────────────────────────

def schema(lv: Level) -> dict:
    """The JSON schema of the strokes a pet of this level may paint."""
    number = {"type": "integer", "minimum": 0, "maximum": 100}
    points = {"type": "array", "minItems": 2, "maxItems": MAX_POINTS,
              "items": {"type": "array", "items": number, "minItems": 2, "maxItems": 2}}

    def shape(kind: str, **fields) -> dict:
        fields = {"kind": {"const": kind},
                  "colour": {"type": "string", "pattern": f"^{_COLOUR.pattern}$"}, **fields}
        return {"type": "object", "properties": fields, "required": list(fields)}

    box = {"x": number, "y": number, "w": number, "h": number}
    return {"type": "array", "minItems": lv.strokes[0], "maxItems": lv.strokes[1], "items": {"anyOf": [
        shape("oval", **box), shape("box", **box), shape("line", points=points), shape("fill", points=points)]}}


def rules(lv: Level) -> str:
    return (
        "strokes: your painting, in crayon on white paper that is 100 wide and 100 high; x grows"
        " to the right and y grows DOWN (0 is the top, 100 the bottom). Later strokes cover earlier"
        " ones, so paint the background first, then the main thing, large and in the middle, then"
        " its details. Never finish with a stroke that covers everything."
        " oval and box: x,y is the centre, w,h the size. line: a crayon line through the points."
        " fill: a filled shape with these corners. colour: any colour, as #rrggbb."
        f" {lv.how} Use {lv.strokes[0]} to {lv.strokes[1]} strokes."
    )


def _number(value) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError("not a number")
    return round(min(100, max(0, value)))


def clean(value, lv: Level) -> list[dict]:
    """The usable strokes of an answer; empty when they show nothing."""
    strokes = []
    for s in value if isinstance(value, list) else []:
        try:
            if not _COLOUR.fullmatch(s["colour"]):
                continue
            stroke = {"kind": s["kind"], "colour": s["colour"]}
            if s["kind"] in ("oval", "box"):
                stroke |= {k: _number(s[k]) for k in "xywh"}
            elif s["kind"] in ("line", "fill"):
                stroke["points"] = [[_number(x), _number(y)] for x, y in s["points"][:MAX_POINTS]]
                if len(stroke["points"]) < 2:
                    continue
            else:
                continue
        except (KeyError, TypeError, ValueError):
            continue
        strokes.append(stroke)
    strokes = strokes[:lv.strokes[1]]
    return strokes if _shows_something(strokes) else []


def _covers(s: dict, x: float, y: float) -> bool:
    if s["kind"] == "box":
        return abs(x - s["x"]) <= s["w"] / 2 and abs(y - s["y"]) <= s["h"] / 2
    if s["kind"] == "oval":
        return bool(s["w"] and s["h"]) and (
            ((x - s["x"]) / (s["w"] / 2)) ** 2 + ((y - s["y"]) / (s["h"] / 2)) ** 2 <= 1)
    points = s["points"]
    if s["kind"] == "line":
        return any(_distance(x, y, a, b) <= 50 / GRID for a, b in zip(points, points[1:]))
    inside = False  # even-odd rule
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _distance(x: float, y: float, a: list, b: list) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    along = ((x - a[0]) * dx + (y - a[1]) * dy) / ((dx * dx + dy * dy) or 1)
    along = min(1, max(0, along))
    return math.hypot(x - a[0] - along * dx, y - a[1] - along * dy)


def _shows_something(strokes: list[dict]) -> bool:
    """The model sometimes paints white on white, or covers it all at the end."""
    cells = Counter()
    for i in range(GRID * GRID):
        x, y = (i % GRID + 0.5) * 100 / GRID, (i // GRID + 0.5) * 100 / GRID
        cells[next((s["colour"] for s in reversed(strokes) if _covers(s, x, y)), PAPER)] += 1
    most = _rgb(cells.most_common(1)[0][0])
    painted = sum(n for colour, n in cells.items()
                  if sum(abs(a - b) for a, b in zip(_rgb(colour), most)) > STANDS_OUT)
    return painted / GRID ** 2 >= MIN_PAINTED


def _rgb(colour: str) -> list[int]:
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


# ── As a picture ──────────────────────────────────────────────────────────────

def _svg_shape(s: dict) -> str:
    colour = COLOURS.get(s["colour"], s["colour"])
    if s["kind"] == "oval":
        return f'<ellipse cx="{s["x"]}" cy="{s["y"]}" rx="{s["w"] / 2}" ry="{s["h"] / 2}" fill="{colour}"/>'
    if s["kind"] == "box":
        return (f'<rect x="{s["x"] - s["w"] / 2}" y="{s["y"] - s["h"] / 2}" width="{s["w"]}"'
                f' height="{s["h"]}" fill="{colour}"/>')
    points = " ".join(f"{x},{y}" for x, y in s["points"])
    if s["kind"] == "fill":
        return f'<polygon points="{points}" fill="{colour}"/>'
    return (f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="2.5"'
            ' stroke-linecap="round" stroke-linejoin="round"/>')


def svg(title: str, strokes: list[dict], wobble: float, seed: int) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="800" viewBox="0 0 100 100">'
        f"<title>{escape(title)}</title>"
        '<filter id="hand" x="-10%" y="-10%" width="120%" height="120%">'
        f'<feTurbulence type="fractalNoise" baseFrequency="0.04" numOctaves="2" seed="{seed}"/>'
        f'<feDisplacementMap in="SourceGraphic" scale="{wobble}" xChannelSelector="R" yChannelSelector="G"/>'
        f'</filter><rect width="100" height="100" fill="{PAPER}"/>'
        f'<g filter="url(#hand)">{"".join(map(_svg_shape, strokes))}</g></svg>'
    )


# ── In the house ──────────────────────────────────────────────────────────────
# A new painting lies on the floor until somebody picks it up; then it is in the
# gallery, and people choose one from there to frame.

def on_floor(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT id, person_id, title FROM pet_paintings WHERE picked_up_at IS NULL
           ORDER BY id DESC LIMIT ?""", (FLOOR_SHOWN,))]


def pick_up(conn: sqlite3.Connection, painting_id: int) -> bool:
    cur = conn.execute(
        "UPDATE pet_paintings SET picked_up_at = COALESCE(picked_up_at, CURRENT_TIMESTAMP) WHERE id = ?",
        (painting_id,))
    conn.commit()
    return cur.rowcount > 0


def framed(conn: sqlite3.Connection) -> dict | None:
    """The painting somebody hung on the wall."""
    row = conn.execute(
        """SELECT id, person_id, title FROM pet_paintings
           WHERE id = (SELECT CAST(value AS INTEGER) FROM config WHERE key = ?)""",
        (WALL_KEY,),
    ).fetchone()
    return dict(row) if row else None


def frame(conn: sqlite3.Connection, painting_id: int | None) -> bool:
    """Hang a painting from the gallery, or with None take down the one that hangs."""
    if painting_id is None:
        conn.execute("DELETE FROM config WHERE key = ?", (WALL_KEY,))
    elif conn.execute("SELECT 1 FROM pet_paintings WHERE id = ? AND picked_up_at IS NOT NULL",
                      (painting_id,)).fetchone():
        conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (WALL_KEY, str(painting_id)))
    else:
        return False
    conn.commit()
    return True
