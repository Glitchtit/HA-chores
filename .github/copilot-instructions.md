# Copilot Instructions for HA-chores

## Build, test, and lint

### Backend (FastAPI + SQLite)

```bash
cd chores
pip install -r requirements.txt
cd app && python -m pytest tests/ -v
python -m pytest tests/test_gamification.py -v
python -m pytest tests/test_scheduler.py -v
python -m pytest tests/test_api.py -v
```

No linter or formatter is configured.

### Frontend (React UI)

```bash
cd chores/frontend
npm install
npm run dev
npm run build
npm test
```

`npm test` runs the node:test unit tests (`src/**/*.test.js`). No linter is configured.

### Integration (custom_components/ha_chores)

```bash
cd custom_components/ha_chores/tests
pip install -r requirements.txt
python -m pytest -q
```

`conftest.py` stubs `homeassistant`, so Home Assistant itself does not need to be installed.

## Architecture

- **Add-on** (`chores/`): Docker container with FastAPI (port 8100) + nginx (port 8099, ingress). Own SQLite DB at `/data/chores.db`.
- **Custom Integration** (`custom_components/ha_chores/`): Runs inside HA Core, creates entities (sensors, todo, calendar), polls add-on API via DataUpdateCoordinator.

## Key conventions

- Version bumps + CHANGELOG on every change (`## X.Y.Z` headers only)
- `config.json`: `hassio_api: true`, `homeassistant_api: true`, `ingress: true`
- nginx injects ingress path via `sub_filter` on the `<meta name="ingress-path">` tag
- Frontend reads `meta[name="ingress-path"]` for API base URL
- s6-overlay `longrun` services with `with-contenv bashio` shebang
- Dark theme, Tailwind CSS, React 18 hooks, Vite, Axios
- Look: Chores has its own, built around the pixel-art cabin (`docs/superpowers/specs/2027-01-01-cabin-redesign-design.md`). Colours are in `tailwind.config.js` (the `gray` scale is plum), shared buttons, fields and bars in `src/index.css`
- Icons: the database and API store emoji. `src/utils/art.js` maps them to the sprites in `src/assets/art/`, `<Art icon={emoji} />` draws them, and an emoji without a sprite shows as itself
- Dialogs: `components/Dialog.jsx` (`Dialog`, and `useConfirm()` instead of `window.confirm`)
- Gamification: XP → levels (sqrt curve), streaks, 10 predefined badges
- Persons synced from HA on startup + periodic refresh
- Notifications via HA Supervisor API → `notify.mobile_app_*`
- Living pets (`app/pet_brain.py`): the only AI code. Talks to the llama.cpp server in the `ai_url` option (empty = off), always with the model that server already has loaded. Pet minds live in `pet_minds`, `pet_memories` and `pet_messages`; what the pets do with their lives (tricks, trips, keepsakes, friendships, the journal) is stored by `app/pet_world.py` in the other `pet_*` tables; never write them into `pet_states`, because that would block undoing a chore. Pets grow on their own (v0.14.0): `app/pet_hobbies.py` stores hobbies (data the frontend `petLife.js` plays, with moves and places from `app/pet_vocabulary.json`) and generic `pet_things`; `app/pet_wishes.py` turns wishes into GitHub issues (`pet-wish` label) that the Torvalds agent builds on `pet-growth/*` branches, fenced to pet files (not `pet_wishes.py` or `pet_senses.py`) by `.github/workflows/pet-fence.yml` (pull_request_target, so a PR cannot change it; script `.github/scripts/pet-fence.sh`, tested in `app/tests/test_ci_fence.py`); shipped wishes go in `app/pet_growth_shipped.json` as `shipped_issues` (GitHub issue numbers; wish ids repeat across houses), or under `shipped_texts` by a few words of the wish when it was built without an issue; `main.py` mounts every `routers/pet_*.py` on its own. See `docs/pet-growth-torvalds.md`. An inner life (v0.15.0), no AI in these: `app/pet_senses.py` reads `person.*`, `media_player.*` and `light.*` states every minute from `pet_brain.life_loop` (presence in `pet_presence`; nothing read leaves the add-on); `app/pet_feelings.py` keeps four feelings (JSON in `pet_minds.feelings`) nudged by events and drifting to a baseline; `app/pet_self.py` holds follow-ups on dated memories, projects, beliefs and the past personality; `app/pet_jar.py` the bubble jar (v0.18.0: a copy of a day's journal and talk in `pet_things`, caught in the 21:00 hour); `app/pet_culture.py` the rituals, in-jokes and nicknames two pets coin in a talk, which `petLife.js` plays; paintings (v0.17.0): the AI only picks shapes, #rrggbb colours and numbers, `app/pet_paintings.py` checks them and renders the SVG, and more paintings made unlock a higher `LEVELS` entry
