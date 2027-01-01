import { artFor } from '../utils/art';

const FILES = import.meta.glob('../assets/art/*.webp', { eager: true, query: '?url', import: 'default' });
export const artUrl = (name) => FILES[`../assets/art/${name}.webp`];

/* One of our sprites: by `name`, or the one drawn for an `icon` emoji from the database. */
export default function Art({ name, icon, size = 46, className = '' }) {
  const src = artUrl(name || artFor(icon));
  if (src) {
    return <img src={src} alt="" width={size} height={size} draggable={false}
                className={`shrink-0 object-contain ${className}`} style={{ width: size, height: size }} />;
  }
  return (
    <span aria-hidden className={`shrink-0 inline-flex items-center justify-center leading-none ${className}`}
          style={{ width: size, height: size, fontSize: size * 0.72 }}>
      {icon || '🧹'}
    </span>
  );
}
