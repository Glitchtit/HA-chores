#!/usr/bin/env python3
"""Edit-based sprite animator for HA-chores pet idle states.

For each pet sprite key (e.g. ``orange_black/adult``), loads the canonical
``idle.png`` plus an eyes-closed version of it and writes ``idle.webp`` next to
the PNG — a 24-frame, 2.4 s blink loop. The eyes-closed version is the AI-edited
``sources/idle_02.png``, or for the sprites in EYES the idle art with the closed
eyes of ``petted.png``, which is the same drawing.

Idempotent — safe to re-run.

CLI:
    python scripts/animate_pets.py                       # all sprites
    python scripts/animate_pets.py orange_black/adult    # one sprite
"""
from __future__ import annotations
import sys
from pathlib import Path
from PIL import Image

PETS_ROOT = Path(__file__).resolve().parent.parent / "src" / "assets" / "pets"
FRAMES = 24
DURATION_MS = 100             # 24 × 100 ms = 2.4 s loop
TARGET_SIZE = 256
QUALITY = 85
WEBP_METHOD = 6

# Sprite keys — one entry per animated idle sprite. The blink schedule is
# fixed (open mostly, brief close at the end of the cycle).
SPRITES = [
    "orange_black/baby",
    "orange_black/teen",
    "blue_black/baby",
    "blue_black/teen",
    "orange_black/adult",
    "orange_black/mythic",
    "blue_black/adult",
    "blue_black/mythic",
]

# Boxes around the eyes as fractions of the sprite: (left, top, right, bottom).
EYES = {
    "orange_black/baby": [(0.25, 0.30, 0.375, 0.435), (0.48, 0.30, 0.63, 0.435)],
    "orange_black/teen": [(0.47, 0.235, 0.58, 0.34), (0.66, 0.235, 0.715, 0.34)],
    "blue_black/baby":   [(0.265, 0.32, 0.38, 0.435), (0.485, 0.32, 0.62, 0.435)],
    "blue_black/teen":   [(0.23, 0.245, 0.35, 0.36), (0.42, 0.245, 0.54, 0.36)],
}


def stage_dir(key: str) -> Path:
    """Resolve <design>/<stage> key to its on-disk directory."""
    design, stage = key.split("/")
    return PETS_ROOT / design / "stages" / stage


def load_sources(key: str) -> tuple[Image.Image, Image.Image]:
    """Return (open_eyes, closed_eyes) both resized to TARGET_SIZE."""
    d = stage_dir(key)
    open_path = d / "idle.png"
    closed_path = d / "sources" / "idle_02.png"
    if not open_path.exists():
        raise FileNotFoundError(f"missing canonical art: {open_path}")
    open_im = Image.open(open_path).convert("RGBA")
    if key in EYES:
        closed_im = open_im.copy()
        petted = Image.open(d / "petted.png").convert("RGBA")
        for box in EYES[key]:
            box = tuple(round(v * open_im.width) for v in box)
            closed_im.paste(petted.crop(box), box)
    elif closed_path.exists():
        closed_im = Image.open(closed_path).convert("RGBA")
    else:
        raise FileNotFoundError(f"missing eyes-closed source: {closed_path}")
    size = (TARGET_SIZE, TARGET_SIZE)
    return open_im.resize(size, Image.LANCZOS), closed_im.resize(size, Image.LANCZOS)


def pick_blink_frame(open_im: Image.Image, closed_im: Image.Image, n: int) -> Image.Image:
    """Blink schedule for frame *n* in 0..FRAMES-1.

    Frames 0–18: open (19 frames)
    Frame 19:    half-blend (going down)
    Frame 20:    closed
    Frame 21:    closed (held)
    Frame 22:    half-blend (coming up)
    Frame 23:    open
    """
    if n in (20, 21):
        return closed_im
    if n in (19, 22):
        return Image.blend(open_im, closed_im, 0.5)
    return open_im


def build(key: str) -> Path:
    open_im, closed_im = load_sources(key)
    frames: list[Image.Image] = []
    for n in range(FRAMES):
        frames.append(pick_blink_frame(open_im, closed_im, n))
    out = stage_dir(key) / "idle.webp"
    frames[0].save(
        out,
        save_all=True,
        append_images=frames[1:],
        duration=DURATION_MS,
        loop=0,
        quality=QUALITY,
        method=WEBP_METHOD,
        lossless=False,
    )
    return out


def main() -> int:
    targets = SPRITES
    if len(sys.argv) > 1:
        wanted = sys.argv[1]
        if wanted not in SPRITES:
            print(f"unknown sprite: {wanted} (have: {', '.join(SPRITES)})")
            return 2
        targets = [wanted]
    for key in targets:
        try:
            out = build(key)
            print(f"{key}: → {out.relative_to(PETS_ROOT.parent.parent.parent)} ({out.stat().st_size // 1024} KB)")
        except FileNotFoundError as e:
            print(f"{key}: SKIP — {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
