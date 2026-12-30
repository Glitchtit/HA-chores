import { useCallback, useEffect, useRef, useState } from 'react';
import * as api from '../api';
import { watchKeyboard } from '../utils/keyboard';
import { toJpeg } from '../utils/picture';
import PictureZoom from './PictureZoom';

const MAX_IMAGES = 4;
const sentPicture = (src) => ({ src, alt: 'Sent picture' });

/* Chat with one pet, plus what it is like and what it remembers.
 * `pet` is an entry of the household view, `onChange` reloads that view. */
export default function PetChat({ pet, petName, activePerson, onChange }) {
  const petId = pet.person_id;
  const unread = pet.mind.unread;
  const [messages, setMessages] = useState([]);
  const [memories, setMemories] = useState([]);
  const [life, setLife] = useState(null); // journal, keepsakes, tricks, places, friends
  const [draft, setDraft] = useState('');
  const [images, setImages] = useState([]); // JPEG data URLs waiting to be sent
  const [sending, setSending] = useState(null); // { text, images } on its way to the pet
  const [error, setError] = useState('');
  const [zoomed, setZoomed] = useState(null); // { src, alt, opener } of the picture shown large
  const [typing, setTyping] = useState(false); // on a touch screen, so a keyboard covers the lower half
  const cardRef = useRef(null);
  const logRef = useRef(null);
  const fileRef = useRef(null);
  const fieldRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const [msgs, mems, lived] = await Promise.all([
        api.getPetMessages(petId, activePerson), api.getPetMemories(petId), api.getPetJournal(petId),
      ]);
      setMessages(msgs);
      setMemories(mems);
      setLife(lived);
    } catch {
      setError('Could not load the chat.');
    }
  }, [petId, activePerson]);

  // `unread` changes when the pet wrote something on its own
  useEffect(() => { load(); }, [load, unread]);

  useEffect(() => {
    if (unread > 0 && activePerson === petId) {
      api.markPetMessagesSeen(petId).then(onChange).catch(() => {});
    }
  }, [unread, activePerson, petId, onChange]);

  useEffect(() => {
    const log = logRef.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages, sending, typing]);

  // Not every Home Assistant app tells the page about the keyboard, so move
  // the field to the upper half instead of measuring.
  useEffect(() => {
    if (!typing) return undefined;
    cardRef.current.scrollIntoView({ block: 'start' });
    return watchKeyboard(fieldRef.current, () => setTyping(false));
  }, [typing]);

  const startTyping = () => setTyping(window.matchMedia('(pointer: coarse)').matches);

  // Buttons next to the field don't take its focus: the card would grow back under the finger
  const keepFocus = (e) => { if (typing && e.target.tagName !== 'INPUT') e.preventDefault(); };

  // Returns whether there were any pictures among the files
  const attach = (files) => {
    const pictures = [...files].filter(f => f.type.startsWith('image/'));
    if (!pictures.length) return false;
    setError(images.length + pictures.length > MAX_IMAGES
      ? `You can send ${MAX_IMAGES} pictures at a time.` : '');
    Promise.all(pictures.slice(0, MAX_IMAGES - images.length).map(toJpeg))
      .then(added => setImages(prev => [...prev, ...added].slice(0, MAX_IMAGES)))
      .catch(() => setError('Could not read that picture.'));
    return true;
  };

  const send = async (e) => {
    e.preventDefault();
    const text = draft.trim();
    if ((!text && !images.length) || sending) return;
    setError('');
    setDraft('');
    setImages([]);
    setSending({ text, images });
    try {
      await api.sendPetMessage(petId, activePerson, text, images);
      await load();
      onChange();
    } catch (err) {
      setDraft(text);
      setImages(images);
      setError(err.response?.status === 503
        ? `${petName} is napping. Try again in a moment.`
        : 'Could not send the message.');
    } finally {
      setSending(null);
    }
  };

  const forget = async (id) => {
    try {
      await api.deletePetMemory(petId, id);
      setMemories(prev => prev.filter(m => m.id !== id));
    } catch {
      setError('Could not delete the memory.');
    }
  };

  const bubble = (key, mine, who, text, pictures = []) => (
    <div key={key} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[80%] rounded-xl px-3 py-2 text-sm break-words ${
        mine ? 'bg-blue-900/60 text-blue-100' : 'bg-gray-700 text-gray-100'}`}>
        {who && <div className="text-[10px] text-gray-400">{who}</div>}
        {pictures.map(({ src, alt }, i) => (
          // fixed height, so the log can scroll to the end before they load
          <button key={i} type="button" aria-label={`Enlarge ${alt}`} className="block max-w-full my-1 cursor-zoom-in"
                  onClick={e => setZoomed({ src, alt, opener: e.currentTarget })}>
            <img src={src} alt={alt} className="h-40 max-w-full object-contain rounded-lg" />
          </button>
        ))}
        {text}
      </div>
    </div>
  );

  return (
    <>
      {zoomed && <PictureZoom {...zoomed} onClose={() => setZoomed(null)} />}
      <div ref={cardRef} className="bg-gray-800 rounded-lg p-4 space-y-3"
           onDragOver={e => e.preventDefault()}
           onDrop={e => { e.preventDefault(); if (activePerson) attach(e.dataTransfer.files); }}>
        <div ref={logRef} role="log" aria-label={`Chat with ${petName}`}
             className={`${typing ? 'h-48' : 'h-[45vh]'} overflow-y-auto space-y-2`}>
          {messages.length === 0 && !sending && (
            <p className="text-sm text-gray-500">Nothing here yet. Say hi to {petName}!</p>
          )}
          {messages.map(m => bubble(
            m.id,
            m.sender && m.sender === activePerson,
            m.sender === activePerson ? null : m.sender ? (m.sender_name || 'Someone') : petName,
            m.text,
            m.painting_id
              ? [{ src: api.paintingUrl(m.painting_id), alt: m.painting_title }]
              : m.images.map(id => sentPicture(api.petImageUrl(petId, id))),
          ))}
          {sending && bubble('sending', true, null, sending.text, sending.images.map(sentPicture))}
          {sending && bubble('typing', false, petName, <span className="animate-pulse">…</span>)}
        </div>

        {error && <p role="alert" className="text-sm text-red-300">{error}</p>}

        {images.length > 0 && (
          <ul onMouseDown={keepFocus} className="flex flex-wrap gap-2">
            {images.map((src, i) => (
              <li key={i} className="relative">
                <img src={src} alt={`Picture ${i + 1} to send`} className="h-16 w-16 object-cover rounded-lg" />
                <button type="button" aria-label={`Remove picture ${i + 1}`}
                        onClick={() => setImages(prev => prev.filter((_, j) => j !== i))}
                        className="absolute -top-2 -right-2 h-6 w-6 rounded-full bg-gray-900 text-gray-300 hover:text-red-300 text-xs">
                  ✕
                </button>
              </li>
            ))}
          </ul>
        )}

        {activePerson ? (
          <form onSubmit={send} onMouseDown={keepFocus} className="flex gap-2">
            {/* No `capture`: phones then offer both the camera and the gallery */}
            <input ref={fileRef} type="file" accept="image/*" multiple hidden
                   onChange={e => { attach(e.target.files); e.target.value = ''; }} />
            <button type="button" onClick={() => fileRef.current.click()}
                    disabled={images.length >= MAX_IMAGES}
                    aria-label="Attach pictures" title="Attach pictures"
                    className="bg-gray-700 hover:bg-gray-600 disabled:opacity-40 rounded-xl px-3 py-2 text-sm">
              📎
            </button>
            <input
              ref={fieldRef}
              onPaste={e => { if (attach(e.clipboardData.files)) e.preventDefault(); }}
              onFocus={startTyping}
              onClick={startTyping} // the keyboard can close and reopen without the focus moving
              onBlur={() => setTyping(false)}
              value={draft}
              onChange={e => setDraft(e.target.value)}
              maxLength={500}
              aria-label={`Message to ${petName}`}
              placeholder={`Talk to ${petName}…`}
              className="flex-1 min-w-0 bg-gray-700 border border-gray-600 focus:border-orange-500 focus:outline-none rounded-lg px-3 py-2 text-sm"
            />
            <button type="submit" disabled={(!draft.trim() && !images.length) || !!sending}
                    className="bg-orange-500 hover:bg-orange-400 disabled:opacity-40 text-white rounded-xl px-4 py-2 text-sm">
              Send
            </button>
          </form>
        ) : (
          <p className="text-sm text-gray-500">Pick who you are at the top to chat.</p>
        )}
      </div>

      {/* Tall while typing, so there is always room to scroll the chat to the top */}
      <div className={`bg-gray-800 rounded-lg p-4 space-y-3 ${typing ? 'min-h-screen' : ''}`}>
        <h3 className="text-sm font-semibold text-gray-300">🐾 About {petName}</h3>
        <p className="text-sm text-gray-400">{pet.mind.personality || 'Still waking up…'}</p>
        {pet.mind.interests.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {pet.mind.interests.map(i => (
              <span key={i} className="bg-gray-700 rounded-full px-3 py-1 text-xs text-gray-300">{i}</span>
            ))}
          </div>
        )}
        {life && <PetLife life={life} petName={petName} onChange={load} />}
        <details>
          <summary className="text-sm text-gray-300 cursor-pointer">
            🧠 Memories ({memories.length})
          </summary>
          <ul className="mt-2 divide-y divide-gray-700">
            {memories.map(m => (
              <li key={m.id} className="flex items-start gap-2 py-2 text-sm text-gray-300">
                <span className="flex-1 min-w-0 break-words">
                  {m.text}
                  <span className="block text-[10px] text-gray-500">
                    {new Date(`${m.created_at.replace(' ', 'T')}Z`).toLocaleDateString()}{m.source && ` · from ${m.source}`}
                  </span>
                </span>
                <button type="button" onClick={() => forget(m.id)} aria-label={`Forget: ${m.text}`}
                        title="Forget" className="text-gray-500 hover:text-red-300 px-2 py-1">✕</button>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </>
  );
}

const JOURNAL_SHOWN = 8;

/* What the pet has been up to: how it feels inside, its journal, tricks, places, keepsakes and friends. */
function PetLife({ life, petName, onChange }) {
  const [allDays, setAllDays] = useState(false);
  const learned = life.tricks.filter(t => t.learned);
  const learning = life.tricks.filter(t => !t.learned);
  const explored = life.places.filter(p => p.visits > 0);
  const days = allDays ? life.journal : life.journal.slice(0, JOURNAL_SHOWN);
  const heading = 'text-xs font-semibold uppercase tracking-wide text-gray-500';
  const chip = 'bg-gray-700 rounded-full px-3 py-1 text-xs text-gray-300';

  return (
    <div className="space-y-4 pt-1">
      <section className="space-y-2">
        <h4 className={heading}>🫀 Inside</h4>
        <p className="text-sm text-gray-300">
          {petName} feels {life.feeling_words}.
        </p>
        {life.project && (
          <div className="flex items-center gap-2 text-sm text-gray-300">
            <span aria-hidden className="w-5 text-center">{life.project.emoji}</span>
            <span className="flex-1 min-w-0 truncate">{life.project.text}</span>
            <span className="text-xs text-gray-500">{life.project.done}/{life.project.steps}</span>
          </div>
        )}
        {life.beliefs.length > 0 && (
          <ul className="space-y-1">
            {life.beliefs.map(b => (
              <li key={b.id} className="flex gap-2 text-sm text-gray-300">
                <span aria-hidden className="w-5 shrink-0 text-center">💭</span>
                <span className="flex-1 min-w-0 break-words">
                  {b.text}
                  <span className="text-[10px] text-gray-500"> · {'●'.repeat(b.confidence)}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
        {life.culture.length > 0 && (
          <ul className="space-y-1">
            {life.culture.map(c => (
              <li key={c.id} className="flex gap-2 text-sm text-gray-300">
                <span aria-hidden className="w-5 shrink-0 text-center">🤝</span>
                <span className="flex-1 min-w-0 break-words">
                  {c.kind === 'ritual' && `Every day at ${c.hour}:00 with ${c.with}: ${c.text}`}
                  {c.kind === 'joke' && `An in-joke with ${c.with}: ${c.text}`}
                  {c.kind === 'nickname' && `With ${c.with}, calls ${c.about} "${c.text}"`}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-2">
        <h4 className={heading}>📖 Journal</h4>
        {days.length === 0 ? (
          <p className="text-sm text-gray-500">Nothing written yet. Give {petName} a little time.</p>
        ) : (
          <ul className="space-y-2">
            {days.map(d => (
              <li key={d.id} className="flex gap-2 text-sm text-gray-300">
                <span aria-hidden className="w-5 shrink-0 text-center">{d.emoji || '•'}</span>
                <span className="flex-1 min-w-0 break-words">
                  {d.text}
                  <span className="block text-[10px] text-gray-500">
                    {new Date(`${d.created_at.replace(' ', 'T')}Z`).toLocaleDateString()}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        )}
        {life.journal.length > JOURNAL_SHOWN && (
          <button type="button" onClick={() => setAllDays(v => !v)}
                  className="text-xs text-orange-400 hover:text-orange-300">
            {allDays ? 'Show less' : `Show all ${life.journal.length}`}
          </button>
        )}
      </section>

      <section className="space-y-2">
        <h4 className={heading}>⭐ Tricks</h4>
        {(learned.length > 0 || learning.length > 0) && (
          <div className="flex flex-wrap gap-2">
            {learned.map(t => <span key={t.id} className={chip}>⭐ {t.label}</span>)}
            {learning.map(t => (
              <span key={t.id} className={`${chip} text-gray-400`}>{t.label} · {t.progress}/{t.needed}</span>
            ))}
          </div>
        )}
        <p className="text-xs text-gray-500">
          {life.can_learn
            ? `Teach ${petName} a trick in the chat: ask it to ${Object.values(life.all_tricks).join(', ')}.`
              + ' It takes three tries, at least an hour apart.'
            : `${petName} is too young for tricks. Hatch first!`}
        </p>
      </section>

      <section className="space-y-2">
        <h4 className={heading}>🎨 Hobbies</h4>
        {life.hobbies.length === 0 ? (
          <p className="text-xs text-gray-500">No hobbies yet. They grow out of what {petName} lives through.</p>
        ) : (
          <ul className="space-y-1">
            {life.hobbies.map(h => (
              <li key={h.id} className="flex items-center gap-2 text-sm text-gray-300">
                <span aria-hidden className="w-5 text-center">{h.emoji}</span>
                <span className="w-32 truncate">
                  {h.name}
                  {!['chat', 'self'].includes(h.origin) && (
                    <span className="block text-[10px] text-gray-500 truncate">from {h.origin}</span>
                  )}
                </span>
                <span className="flex-1 h-1.5 rounded-full bg-gray-700 overflow-hidden"
                      role="meter" aria-label={`${h.name} strength`} aria-valuenow={h.strength}
                      aria-valuemin={0} aria-valuemax={100}>
                  <span className="block h-full bg-pink-500" style={{ width: `${h.strength}%` }} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {life.wishes.length > 0 && (
        <section className="space-y-2">
          <h4 className={heading}>🌠 Wishes</h4>
          <ul className="space-y-2">
            {life.wishes.map(w => <Wish key={w.id} wish={w} onChange={onChange} />)}
          </ul>
        </section>
      )}

      <section className="space-y-2">
        <h4 className={heading}>🗺️ Places · {explored.length} of {life.places_total} explored</h4>
        {life.places.length === 0 ? (
          <p className="text-xs text-gray-500">{petName} will go exploring once it has hatched.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {life.places.map(p => (
              <span key={p.id} className={`${chip} ${p.visits ? '' : 'text-gray-500'}`}
                    title={p.visits ? `${p.visits} ${p.visits === 1 ? 'visit' : 'visits'}` : 'Not explored yet'}>
                {p.visits ? `${p.emoji} ${p.name}` : '❔'}
              </span>
            ))}
          </div>
        )}
        {life.places.length < life.places_total && life.places.length > 0 && (
          <p className="text-xs text-gray-500">More of the world opens up as {petName} grows.</p>
        )}
      </section>

      {life.keepsakes.length > 0 && (
        <section className="space-y-2">
          <h4 className={heading}>🎒 Keepsakes</h4>
          <ul className="flex flex-wrap gap-2">
            {life.keepsakes.map(k => (
              <li key={k.id} className={chip}>{k.emoji} {k.name}</li>
            ))}
          </ul>
        </section>
      )}

      {life.friends.length > 0 && (
        <section className="space-y-2">
          <h4 className={heading}>💞 Friends</h4>
          <ul className="space-y-1">
            {life.friends.map(f => (
              <li key={f.person_id} className="flex items-center gap-2 text-sm text-gray-300">
                <span className="w-28 truncate">{f.name}</span>
                <span className="flex-1 h-1.5 rounded-full bg-gray-700 overflow-hidden">
                  <span className="block h-full bg-pink-500" style={{ width: `${f.closeness}%` }} />
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

const VETO_MS = 24 * 3600 * 1000;

function wishStatus(wish) {
  if (wish.status === 'ready') {
    const left = new Date(`${wish.ready_at.replace(' ', 'T')}Z`).getTime() + VETO_MS - Date.now();
    // past its day and still here: no token, or wishes were switched off
    return left > 0 ? `Sending in ${Math.ceil(left / 3600_000)} h` : 'Waiting to be sent';
  }
  return {
    open: `Wished by ${wish.pets} ${wish.pets === 1 ? 'pet' : 'pets'}`,
    dream: 'Just a dream',
    filed: 'On its way',
    shipped: 'Came true ✨',
  }[wish.status] || '';
}

/* One wish. While it waits to be sent, anyone can stop it. */
function Wish({ wish, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const stop = async () => {
    setBusy(true);
    setError('');
    try {
      await api.vetoWish(wish.id);
      await onChange();
    } catch {
      setError('Could not stop it. It may have been sent already.');
      setBusy(false);
    }
  };
  return (
    <li className="text-sm text-gray-300">
      {wish.text}
      <span className="flex items-center gap-2 text-xs text-gray-500">
        {wishStatus(wish)}
        {wish.status === 'ready' && (
          <button type="button" onClick={stop} disabled={busy}
                  className="ml-auto rounded-xl bg-gray-700 hover:bg-gray-600 disabled:opacity-50 px-3 py-1 text-xs text-gray-200">
            Don&apos;t send
          </button>
        )}
      </span>
      {error && <span className="block text-xs text-red-300">{error}</span>}
    </li>
  );
}
