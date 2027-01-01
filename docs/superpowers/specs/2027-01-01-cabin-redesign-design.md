# The cabin redesign

Mockups: https://claude.ai/artifact/GBDpwDpTriz1rBe7TgoNgj (round 2, approved 2027-01-01).

## Why

The UI should feel modern, vibrant and made on purpose, with its own graphics. The pixel-art cabin and
axolotls are the best thing in the app, and everything around them was slate cards and system emoji.

## Approaches

- **A. The cabin is home.** The living room scene opens the app, chores sit in a calm list under it.
- **B. Axolotl colours.** Flat bright blocks, big sprites. Bright at night, few chores per screen.
- **C. Quest board.** Wood, parchment, pixel frames, a boss always on top. Furthest from modern.

Picked: A, and in boss weeks C's boss fight takes over the cabin.

## What is decided

- Five tabs: Today, Chores, Pets, Scores, Settings. Today takes in My Chores (skip, undo, coming up);
  Scores takes in leaderboard, stats and achievements. No feature goes away.
- One big moment: Done sends the chore flying into the cabin, its mess goes, the pet cheers. Level-ups,
  badges and boss defeats stay big. Constant glows, shimmer, confetti on every chore go.
- Work lands on a local branch; nothing is pushed.

## How (our calls)

- Palette: Tailwind's `gray` is remapped to night plum, so screens we do not restructure follow along.
  Ember `#ff8b3d` for the one main action, candle `#ffd27a` for selection, ice `#8fd6fb` for other people.
- Type: Gabarito, self-hosted. Sentence case, no tracked capitals.
- Art: pixel sprites in `src/assets/art/`, looked up by the emoji the database already stores
  (`utils/art.js`). An emoji without a sprite is shown as it is. No schema, API or integration change for it.
- The cabin on Today is the same living scene as on Pets.
- Bosses (`app/bosses.py`) grow out of neglect: one chore 7 days late, or three chores 3 days late. The type of
  the most overdue chore picks the boss and its reward; the late chores are its health. It stays 7 days, then two
  quiet weeks. On the live history of July to December 2026 that is eight bosses.
- Native `confirm()` boxes become in-app dialogs.

## Not in scope

The backend (except bosses), the HA integration, pet behaviour, a light theme, the sibling add-ons.

## Changed after the first try (2027-01-01)

- On a wide screen the cabin takes at most about half the window's height, and the page has one scrollbar.
- Mess piles have no titles: the sprite says it.
- Pets and piles only stand where that makes sense (`utils/petLife.js`): the floor, and pets also on the
  windowsill, the bed and in the loft.
- Moving pets, piles and nameplates by hand is gone, with its routes (`/api/pets/layout`,
  `/api/cosmetics/nameplates/placed`) and the `placed_nameplates` table. An equipped nameplate hangs by itself.
  So "no feature goes away" and "backend not in scope" above hold for everything but this.
