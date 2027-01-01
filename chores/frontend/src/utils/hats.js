/* Where the head is in each pet sprite, measured on the art as fractions of the
 * square image: [centre of the head, top of the head, width of the head].
 * Eggs wear the hat on the shell. Remeasure when a sprite is redrawn. */
export const HEADS = {
  orange_black: {
    egg:    { idle: [0.5, 0.165, 0.42],  happy: [0.5, 0.13, 0.42],   petted: [0.5, 0.165, 0.42], sleep: [0.5, 0.165, 0.42] },
    baby:   { idle: [0.475, 0.175, 0.47], happy: [0.475, 0.175, 0.47], petted: [0.475, 0.175, 0.47], sleep: [0.695, 0.435, 0.38] },
    teen:   { idle: [0.56, 0.17, 0.28],  happy: [0.56, 0.17, 0.28],  petted: [0.56, 0.17, 0.28], sleep: [0.675, 0.595, 0.275] },
    adult:  { idle: [0.57, 0.16, 0.4],   happy: [0.56, 0.16, 0.4],   petted: [0.56, 0.16, 0.4], sleep: [0.575, 0.26, 0.36] },
    mythic: { idle: [0.64, 0.225, 0.29], happy: [0.64, 0.225, 0.29], petted: [0.645, 0.225, 0.29], sleep: [0.69, 0.445, 0.29] },
    base:   { idle: [0.505, 0.24, 0.5],  happy: [0.56, 0.16, 0.33],  petted: [0.505, 0.24, 0.5], sad: [0.685, 0.27, 0.38] },
  },
  blue_black: {
    egg:    { idle: [0.5, 0.215, 0.36],  happy: [0.5, 0.12, 0.42],   petted: [0.5, 0.19, 0.36], sleep: [0.5, 0.215, 0.36] },
    baby:   { idle: [0.485, 0.195, 0.44], happy: [0.485, 0.195, 0.44], petted: [0.475, 0.195, 0.44], sleep: [0.695, 0.415, 0.38] },
    teen:   { idle: [0.42, 0.17, 0.37],  happy: [0.42, 0.17, 0.37],  petted: [0.42, 0.17, 0.37], sleep: [0.68, 0.47, 0.35] },
    adult:  { idle: [0.49, 0.22, 0.36],  happy: [0.495, 0.22, 0.37], petted: [0.495, 0.22, 0.37], sleep: [0.625, 0.515, 0.35] },
    mythic: { idle: [0.69, 0.28, 0.31],  happy: [0.685, 0.28, 0.31], petted: [0.69, 0.28, 0.31], sleep: [0.685, 0.385, 0.3] },
    base:   { idle: [0.5, 0.15, 0.5],    happy: [0.57, 0.135, 0.3],  petted: [0.5, 0.16, 0.52], sad: [0.64, 0.22, 0.48] },
  },
};

/* The same for each hat: [centre of the opening, the height that rests on the
 * top of the head, the width that spans the head]. */
export const HATS = {
  hat_party:        [0.5, 0.67, 0.5],
  hat_crown:        [0.5, 0.7, 0.62],
  hat_chef:         [0.5, 0.75, 0.5],
  hat_top:          [0.5, 0.69, 0.6],
  hat_wizard:       [0.5, 0.67, 0.5],
  hat_beanie:       [0.5, 0.68, 0.66],
  hat_cowboy:       [0.5, 0.63, 0.5],
  hat_pirate:       [0.5, 0.57, 0.56],
  hat_viking:       [0.5, 0.6, 0.6],
  hat_propeller:    [0.5, 0.61, 0.5],
  hat_cat_ears:     [0.5, 0.35, 0.58],
  hat_fox_ears:     [0.5, 0.47, 0.48],
  hat_bunny_ears:   [0.5, 0.52, 0.42],
  hat_flower_crown: [0.5, 0.44, 0.78],
  hat_santa:        [0.39, 0.64, 0.57],
  hat_sun:          [0.5, 0.69, 0.48],
  hat_beret:        [0.52, 0.6, 0.55],
  hat_graduate:     [0.5, 0.62, 0.48],
  hat_halo:         [0.5, 0.74, 0.85],
  hat_laurel:       [0.5, 0.43, 0.76],
  hat_teacup:       [0.575, 0.59, 0.68],
  hat_basket:       [0.5, 0.54, 0.8],
  hat_lid:          [0.5, 0.74, 0.88],
  hat_saucepan:     [0.345, 0.52, 0.6],
  hat_hardhat:      [0.5, 0.55, 0.78],
  hat_frog:         [0.5, 0.67, 0.8],
  hat_mushroom:     [0.5, 0.64, 0.66],
  hat_pumpkin:      [0.5, 0.77, 0.8],
  hat_sauna:        [0.5, 0.77, 0.8],
  hat_sombrero:     [0.5, 0.66, 0.42],
  hat_strawberry:   [0.5, 0.7, 0.68],
  hat_cake:         [0.49, 0.76, 0.84],
  hat_duck:         [0.5, 0.9, 1.4],
  hat_headphones:   [0.5, 0.345, 0.64],
  hat_antlers:      [0.5, 0.52, 0.54],
  hat_dragon:       [0.5, 0.52, 0.58],
  hat_ice:          [0.505, 0.68, 0.72],
  hat_student:      [0.5, 0.7, 0.8],
  hat_sailor:       [0.5, 0.64, 0.72],
  hat_detective:    [0.5, 0.76, 0.84],
  hat_jester:       [0.5, 0.72, 0.6],
};

/* Box for the hat image in percent of the pet sprite. The sprite falls back
 * from stage to base art (see SpriteFrame), and the head with it. */
export function hatBox(design, stage, state, hatId) {
  const heads = HEADS[design] || HEADS.orange_black;
  const [headX, headY, headW] = heads[stage]?.[state] || heads.base[state] || heads.base.idle;
  const [x, y, w] = HATS[hatId] || [0.5, 0.75, 0.6];
  const width = headW / w;
  return {
    left: `${(headX - x * width) * 100}%`,
    top: `${(headY - y * width) * 100}%`,
    width: `${width * 100}%`,
  };
}
