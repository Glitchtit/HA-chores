#!/usr/bin/env python3
"""Animate the HA-chores particle effects.

Cuts each particle's PNG into its separate pieces (leaves, hearts, ...) and
writes a calm looping WebP alongside, where every piece drifts and fades in
and out on its own. Idempotent — safe to re-run.

CLI:
    python scripts/animate_particles.py            # all particles
    python scripts/animate_particles.py snow       # just particle_snow
"""
from __future__ import annotations
import math
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent / "src" / "assets" / "pets" / "cosmetics" / "particles"
SIZE = 256
FRAMES = 60
DURATION_MS = 100             # 60 × 100 ms = 6 s loop
PIECE_SCALE = 0.6
BIGGER = {"particle_sparkle": 0.9, "particle_music": 0.8, "particle_paws": 0.7, "particle_lightning": 0.7, "particle_stars": 0.75, "particle_confetti": 1.3, "particle_fireflies": 1.0, "particle_clovers": 0.8, "particle_treats": 0.9, "particle_butterflies": 0.8, "particle_ghosts": 0.9, "particle_feathers": 0.75}
SPREAD = 1.3                  # push pieces outwards, so they show around the pet
MASK = 128                    # resolution used for telling pieces apart
MIN_PIECE = 12                # mask pixels; smaller ones are stray specks

# name: (vertical drift, sideways sway, tilt) — fractions of the canvas, degrees
MOTION = {
    "particle_sparkle":   (0, 0, 0),
    "particle_stars":     (0, 0, 0),
    "particle_lightning": (0, 0, 0),
    "particle_paws":      (0, 0, 0),
    "particle_rainbow":   (0, 0, 4),
    "particle_hearts":    (-0.16, 0.02, 0),
    "particle_bubbles":   (-0.20, 0.03, 0),
    "particle_fire":      (-0.10, 0.01, 0),
    "particle_music":     (-0.16, 0.03, 8),
    "particle_snow":      (0.20, 0.03, 15),
    "particle_leaves":    (0.20, 0.05, 20),
    "particle_blossoms":  (0.18, 0.04, 15),
    "particle_fireflies": (-0.06, 0.06, 0),
    "particle_planets":   (0, 0, 6),
    "particle_clovers":   (0, 0, 12),
    "particle_treats":    (0.10, 0.02, 12),
    "particle_butterflies": (-0.08, 0.07, 10),
    "particle_ghosts":    (-0.14, 0.05, 0),
    "particle_fish":      (0, 0.10, 0),
    "particle_coins":     (0.18, 0, 0),
    "particle_confetti":  (0.22, 0.04, 25),
    "particle_feathers":  (0.20, 0.07, 25),
}


def split_pieces(im: Image.Image, scale: float = PIECE_SCALE) -> list[tuple[Image.Image, float, float]]:
    """Return (shrunken piece, centre x, centre y) for every separate shape."""
    alpha = im.getchannel("A")
    mask = alpha.resize((MASK, MASK), Image.BOX).point(lambda a: 255 * (a > 40))
    mask = mask.filter(ImageFilter.MaxFilter(3))  # keep pieces and their outline together
    pieces = []
    for at in range(MASK * MASK):
        x, y = at % MASK, at // MASK
        if mask.getpixel((x, y)) != 255:
            continue
        ImageDraw.floodfill(mask, (x, y), 128)
        piece_mask = mask.point(lambda v: 255 * (v == 128))
        mask = mask.point(lambda v: 255 * (v == 255))
        if piece_mask.histogram()[255] < MIN_PIECE:
            continue
        piece = im.copy()
        piece.putalpha(ImageChops.multiply(alpha, piece_mask.resize(im.size, Image.NEAREST)))
        left, top, right, bottom = piece.getchannel("A").getbbox()
        k = SIZE / im.width
        size = [max(1, round(v * k * scale)) for v in (right - left, bottom - top)]
        pieces.append((piece.crop((left, top, right, bottom)).resize(size, Image.LANCZOS),
                       (left + right) / 2 * k, (top + bottom) / 2 * k))
    return pieces


def spread(centre: float, length: int, travel: float) -> float:
    """Move a piece away from the middle, but keep its whole path on the canvas."""
    margin = min(SIZE / 2, length * 0.6 + travel * SIZE)
    return min(max(SIZE / 2 + (centre - SIZE / 2) * SPREAD, margin), SIZE - margin)


def build(name: str) -> Path:
    drift, sway, tilt = MOTION[name]
    pieces = split_pieces(Image.open(ROOT / f"{name}.png").convert("RGBA"), BIGGER.get(name, PIECE_SCALE))
    frames = []
    for n in range(FRAMES):
        frame = Image.new("RGBA", (SIZE, SIZE))
        for i, (piece, x, y) in enumerate(pieces):
            life = (n / FRAMES + i * 0.618) % 1  # golden ratio: no two pieces in step
            swing = math.sin(life * 2 * math.pi)
            p = piece.rotate(tilt * swing, resample=Image.BICUBIC, expand=True)
            fade = math.sin(life * math.pi)      # invisible where the path restarts
            p.putalpha(p.getchannel("A").point(lambda a: round(a * fade)))
            px = spread(x, piece.width, sway) + sway * SIZE * swing
            py = spread(y, piece.height, abs(drift) / 2) + drift * SIZE * (life - 0.5)
            frame.alpha_composite(p, (max(0, round(px - p.width / 2)), max(0, round(py - p.height / 2))))
        frames.append(frame)
    out = ROOT / f"{name}.webp"
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=DURATION_MS,
                   loop=0, quality=80, method=6)
    return out


def main() -> int:
    targets = list(MOTION)
    if len(sys.argv) > 1:
        full = f"particle_{sys.argv[1].removeprefix('particle_')}"
        if full not in MOTION:
            print(f"unknown particle: {sys.argv[1]} (have: {', '.join(MOTION)})")
            return 2
        targets = [full]
    for name in targets:
        out = build(name)
        print(f"{name}: {out.name} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
