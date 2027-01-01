// Every picture under assets/pets/cosmetics, by file name: the file name is the cosmetic's id.
// The effects' PNGs are left out: they are only what animate_particles.py draws from.
const FILES = import.meta.glob([
  '../assets/pets/cosmetics/{hats,backgrounds,nameplates}/*.{png,webp}',
  '../assets/pets/cosmetics/particles/*.webp',
], { eager: true, query: '?url', import: 'default' });

/** Cosmetic id → picture. An item without one shows its emoji. */
export const COSMETIC_IMG = Object.fromEntries(
  Object.entries(FILES).map(([path, url]) => [path.match(/(\w+)\.\w+$/)[1], url]),
);
