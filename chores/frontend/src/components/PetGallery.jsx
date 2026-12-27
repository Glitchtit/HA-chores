import { useCallback, useEffect, useState } from 'react';
import * as api from '../api';
import PictureZoom from './PictureZoom';

/* Every painting that was picked up from the floor. People choose here which one
 * is framed in the house. `nameOf` turns a person id into the pet's name. */
export default function PetGallery({ nameOf, onFloor, onChange }) {
  const [gallery, setGallery] = useState(null);
  const [zoomed, setZoomed] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setGallery(await api.getPaintings());
    } catch {
      setError('Could not load the gallery.');
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  const frame = async (id) => {
    setError('');
    try {
      await api.framePainting(id);
      await load();
      onChange();
    } catch {
      setError('Could not change the frame.');
    }
  };

  return (
    <div className="bg-gray-800 rounded-lg p-4 space-y-3">
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      {onFloor > 0 && (
        <p className="text-sm text-gray-300">
          🎨 {onFloor === 1 ? 'A new painting lies' : 'New paintings lie'} on the floor of the house. Tap to pick up.
        </p>
      )}
      {gallery && Object.keys(gallery.painters).length > 0 && (
        <div className="flex flex-wrap gap-2">
          {Object.entries(gallery.painters).map(([id, p]) => (
            <span key={id} className="bg-gray-700 rounded-full px-3 py-1 text-xs text-gray-300">
              {nameOf(id)}: {p.level} · {p.made} painted
            </span>
          ))}
        </div>
      )}
      {gallery?.paintings.length === 0 && (
        <p className="text-sm text-gray-500">
          Nothing here yet. Ask a pet in the chat to draw something, then pick the painting up from the floor.
        </p>
      )}
      <ul className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        {gallery?.paintings.map(p => {
          const framed = gallery.framed?.id === p.id;
          const src = api.paintingUrl(p.id);
          return (
            <li key={p.id} className="space-y-1 min-w-0">
              <button type="button" aria-label={`Enlarge ${p.title}`} className="block w-full cursor-zoom-in"
                      onClick={e => setZoomed({ src, alt: p.title, opener: e.currentTarget })}>
                <img src={src} alt={p.title} loading="lazy"
                     className={`w-full aspect-square rounded-lg ${framed ? 'ring-2 ring-orange-500' : ''}`} />
              </button>
              <p className="text-sm text-gray-200 truncate" title={p.title}>{p.title}</p>
              <p className="text-[10px] text-gray-500">
                {nameOf(p.person_id)} · {new Date(`${p.created_at.replace(' ', 'T')}Z`).toLocaleDateString()}
              </p>
              <button type="button" onClick={() => frame(framed ? null : p.id)}
                      className="w-full bg-gray-700 hover:bg-gray-600 rounded-xl px-3 py-1.5 text-xs text-gray-200">
                {framed ? 'Take down' : '🖼️ Frame in the house'}
              </button>
            </li>
          );
        })}
      </ul>
      {zoomed && <PictureZoom {...zoomed} onClose={() => setZoomed(null)} />}
    </div>
  );
}
