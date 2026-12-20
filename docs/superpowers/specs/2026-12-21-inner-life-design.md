# Inner life — design (Chores 0.15.0)

Thomas asked to implement all six ideas for simulating sentience: noticing the real house, lasting feelings, looking ahead, opinions and a sense of self, imperfection, and a shared culture between pets. The calls below are Claude's, made without further questions (Thomas: "implement 1-6").

Constraints carried over: everything AI-driven is off without `ai_url`; nothing here leaves the house; pet minds never write `pet_states`; UI copy is English; the household's privacy holds (house states stay in the add-on).

## 1. Noticing the real house — `app/pet_senses.py`

- `ha_client.get_states()` reads `/api/states` once a minute (no AI). The life loop now wakes every 60 s to sense, and runs the AI tick every 600 s as before.
- `read_house(states)` (pure): each `person.*` home or away, whether any `media_player` is `playing`, how many `light.*` are on.
- `pet_presence (person_id, home, since)` remembers who is home. A change is an event: **arrived** or **left**. The first sighting is not an event.
- Arrival: the owner's pet gets the thought "{owner} is home!" (no AI) and the `owner_home` feeling. Leaving: `owner_left`.
- The prompt says who is home and for how long, who has been away and since when, whether music is playing, and whether the lights are off.
- The household view carries `house: {music, lights_on}` and per pet `mind.owner_home`, `mind.owner_since`.
- The house: when its owner arrived in the last 10 minutes, a pet hurries to the front of the room and dances with 💕, once per arrival. While music plays, awake pets dance more (♪).

## 2. Feelings that carry over — `app/pet_feelings.py`

- Four feelings, 0–100, in `pet_minds.feelings` (JSON): lonely (baseline 20), content (50), curious (40), restless (30).
- Events nudge them: chat, talk, owner home, owner left, trip, new hobby, trick learned, wish came true, project done or abandoned.
- Every tick each drifts 10% of the way back to its baseline per hour, plus a little random noise (±3), so moods are not always explained. With the owner away over a day, lonely's baseline is 60.
- The prompt gets the feelings in words ("quite lonely, very curious"). The house uses them: restless → roams more, curious → visits places more, content → fidgets and sits, lonely → seeks the others and sighs.

## 3. Looking ahead — `app/pet_self.py`

- **Follow-ups.** `remember` items get an optional `date` (YYYY-MM-DD); `pet_memories` gains `on_date` and `followed_up` (0 none, 1 wished luck, 2 asked). On the day, before 15:00 the pet wishes luck; from 17:00, or the day after, it asks how it went. A due follow-up makes the pet's daily phone message happen (still one a day) and is marked done.
- **Projects.** At night `invent` may instead start a project (one at a time): a short goal tied to the pet's life, 2–7 steps, 1–7 days. Each night it advances (more likely when content, less when restless). Finished: journal ✅ and content. Two days overdue: given up, journal, a little sad. The prompt shows the project and its progress.

## 4. Opinions and a sense of self — `app/pet_self.py`

- `pet_beliefs (id, person_id, about, text, confidence 1–5)`, at most 12 per pet. In `reflect`, the AI may add a belief about a housemate, another pet, or itself, make one stronger or weaker, or find one **wrong**: it is dropped and the journal says 💡 "I thought … — I was wrong!".
- `pet_minds.past_personality`, `past_at`: the personality a month ago. On Sunday nights `reflect` also writes a look-back (🪞 "I used to …"); after 30 days the snapshot moves on.
- The prompt lists the beliefs; chat and thoughts can use them.

## 5. Imperfection

- In `recall`, an old (14+ days), minor (importance ≤ 2) memory is left out a quarter of the time, and some old memories are marked "(not quite sure)". The prompt lets the pet hedge or get such details slightly wrong.
- A pet's favourite place in the house shifts from week to week.

## 6. A shared culture — `app/pet_culture.py`

- `pet_culture (id, kind, text, a, b, about, place, moves, hour, created_at)`, kinds: ritual, joke, nickname. At most 6 per pair.
- In `talk`, the AI may coin one: an in-joke, a nickname the two use for a person, or a ritual (a place, 1–4 moves from the vocabulary, an hour 7–21). Journal 🤝 for both.
- The prompt shows a pet's jokes, nicknames and rituals with each friend.
- The house: at a ritual's hour, once a day, the two pets meet at its place and do it together.

## The pet's page

The chat tab's About panel adds: 🫀 feelings in words, 🎯 project with progress, 💭 beliefs, 🤝 shared with friends (rituals, jokes, nicknames).

## Not doing

No new sprites. No reading of anything beyond persons, media players and lights. No new options: the existing `ai_url` and `pet_growth` cover it (`pet_growth: off` also stops projects).
