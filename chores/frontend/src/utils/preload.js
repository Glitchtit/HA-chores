/* Which pictures the pet page warms up: for each pet in the house, the sprites
 * of its own design and stage (so idle/happy/petted/sleep swaps are instant),
 * the base sprites it falls back to, and the cosmetics it wears. Not every
 * sprite of every design: those are 2048x2048 PNGs, ~50 MB together. */
export function preloadUrls(pets, { sprites, stageSprites, cosmeticImg }) {
  const urls = new Set();
  for (const pet of pets || []) {
    for (const src of Object.values(sprites[pet.pet_design] || sprites.orange_black)) urls.add(src);
    for (const src of Object.values(stageSprites[pet.pet_design]?.[pet.stage] || {})) urls.add(src);
    for (const worn of Object.values(pet.equipped || {})) {
      if (cosmeticImg[worn?.id]) urls.add(cosmeticImg[worn.id]);
    }
  }
  return [...urls];
}
