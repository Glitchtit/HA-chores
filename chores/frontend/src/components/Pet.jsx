import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import * as api from '../api';
import { placeBubble } from '../utils/bubble';
import { preloadUrls } from '../utils/preload';
import { hatBox } from '../utils/hats';
import { placePapers } from '../utils/papers';
import {
  actionAnimation, headSide, isMirrored, landmarks, positionOf, shadowAnimation, standingPlace, step, tripMs,
  remembrance,
} from '../utils/petLife';
import PetChat from './PetChat';
import PetJar, { JarOnShelf } from './PetJar';
import PetGallery from './PetGallery';
import PictureZoom from './PictureZoom';
import PetShop from './PetShop';

import houseBgDay            from '../assets/pets/house/background-day.png';
import houseBgDayRain        from '../assets/pets/house/background-day-rain.png';
import houseBgDayFilthy      from '../assets/pets/house/background-day-filthy.png';
import houseBgDayRainFilthy  from '../assets/pets/house/background-day-rain-filthy.png';
import houseBgNight          from '../assets/pets/house/background-night.png';
import houseBgNightRain      from '../assets/pets/house/background-night-rain.png';
import houseBgNightFilthy    from '../assets/pets/house/background-night-filthy.png';
import houseBgNightRainFilthy from '../assets/pets/house/background-night-rain-filthy.png';
// Seasonal house backgrounds (v0.6.0) — 4 seasons × 8 day/night×rain×filthy variants
import spring_day                   from '../assets/pets/house/seasons/spring/day.png';
import spring_dayRain                from '../assets/pets/house/seasons/spring/day-rain.png';
import spring_dayFilthy              from '../assets/pets/house/seasons/spring/day-filthy.png';
import spring_dayRainFilthy          from '../assets/pets/house/seasons/spring/day-rain-filthy.png';
import spring_night                  from '../assets/pets/house/seasons/spring/night.png';
import spring_nightRain              from '../assets/pets/house/seasons/spring/night-rain.png';
import spring_nightFilthy            from '../assets/pets/house/seasons/spring/night-filthy.png';
import spring_nightRainFilthy        from '../assets/pets/house/seasons/spring/night-rain-filthy.png';
import summer_day                    from '../assets/pets/house/seasons/summer/day.png';
import summer_dayRain                 from '../assets/pets/house/seasons/summer/day-rain.png';
import summer_dayFilthy               from '../assets/pets/house/seasons/summer/day-filthy.png';
import summer_dayRainFilthy           from '../assets/pets/house/seasons/summer/day-rain-filthy.png';
import summer_night                   from '../assets/pets/house/seasons/summer/night.png';
import summer_nightRain               from '../assets/pets/house/seasons/summer/night-rain.png';
import summer_nightFilthy             from '../assets/pets/house/seasons/summer/night-filthy.png';
import summer_nightRainFilthy         from '../assets/pets/house/seasons/summer/night-rain-filthy.png';
import autumn_day                     from '../assets/pets/house/seasons/autumn/day.png';
import autumn_dayRain                  from '../assets/pets/house/seasons/autumn/day-rain.png';
import autumn_dayFilthy                from '../assets/pets/house/seasons/autumn/day-filthy.png';
import autumn_dayRainFilthy            from '../assets/pets/house/seasons/autumn/day-rain-filthy.png';
import autumn_night                    from '../assets/pets/house/seasons/autumn/night.png';
import autumn_nightRain                from '../assets/pets/house/seasons/autumn/night-rain.png';
import autumn_nightFilthy              from '../assets/pets/house/seasons/autumn/night-filthy.png';
import autumn_nightRainFilthy          from '../assets/pets/house/seasons/autumn/night-rain-filthy.png';
import winter_day                      from '../assets/pets/house/seasons/winter/day.png';
import winter_dayRain                   from '../assets/pets/house/seasons/winter/day-rain.png';
import winter_dayFilthy                 from '../assets/pets/house/seasons/winter/day-filthy.png';
import winter_dayRainFilthy             from '../assets/pets/house/seasons/winter/day-rain-filthy.png';
import winter_night                     from '../assets/pets/house/seasons/winter/night.png';
import winter_nightRain                 from '../assets/pets/house/seasons/winter/night-rain.png';
import winter_nightFilthy               from '../assets/pets/house/seasons/winter/night-filthy.png';
import winter_nightRainFilthy           from '../assets/pets/house/seasons/winter/night-rain-filthy.png';
import orangeIdle     from '../assets/pets/orange_black/idle.png';
import orangeHappy    from '../assets/pets/orange_black/happy.png';
import orangeSad      from '../assets/pets/orange_black/sad.png';
import orangePetted   from '../assets/pets/orange_black/petted.png';
import blueIdle       from '../assets/pets/blue_black/idle.png';
import blueHappy      from '../assets/pets/blue_black/happy.png';
import blueSad        from '../assets/pets/blue_black/sad.png';
import bluePetted     from '../assets/pets/blue_black/petted.png';
// Evolution stage sprites (idle/happy/petted per stage, v0.5.2)
import stageOrangeEggIdle      from '../assets/pets/orange_black/stages/egg/idle.png';
import stageOrangeEggHappy     from '../assets/pets/orange_black/stages/egg/happy.png';
import stageOrangeEggPetted    from '../assets/pets/orange_black/stages/egg/petted.png';
import stageOrangeBabyIdle     from '../assets/pets/orange_black/stages/baby/idle.webp';
import stageOrangeBabyHappy    from '../assets/pets/orange_black/stages/baby/happy.png';
import stageOrangeBabyPetted   from '../assets/pets/orange_black/stages/baby/petted.png';
import stageOrangeBabySleep from '../assets/pets/orange_black/stages/baby/sleep.png';
import stageOrangeTeenIdle     from '../assets/pets/orange_black/stages/teen/idle.webp';
import stageOrangeTeenHappy    from '../assets/pets/orange_black/stages/teen/happy.png';
import stageOrangeTeenPetted   from '../assets/pets/orange_black/stages/teen/petted.png';
import stageOrangeTeenSleep from '../assets/pets/orange_black/stages/teen/sleep.png';
import stageOrangeAdultIdle    from '../assets/pets/orange_black/stages/adult/idle.webp';
import stageOrangeAdultHappy   from '../assets/pets/orange_black/stages/adult/happy.png';
import stageOrangeAdultPetted  from '../assets/pets/orange_black/stages/adult/petted.png';
import stageOrangeAdultSleep from '../assets/pets/orange_black/stages/adult/sleep.png';
import stageOrangeMythicIdle   from '../assets/pets/orange_black/stages/mythic/idle.webp';
import stageOrangeMythicHappy  from '../assets/pets/orange_black/stages/mythic/happy.png';
import stageOrangeMythicPetted from '../assets/pets/orange_black/stages/mythic/petted.png';
import stageOrangeMythicSleep from '../assets/pets/orange_black/stages/mythic/sleep.png';
import stageBlueEggIdle        from '../assets/pets/blue_black/stages/egg/idle.png';
import stageBlueEggHappy       from '../assets/pets/blue_black/stages/egg/happy.png';
import stageBlueEggPetted      from '../assets/pets/blue_black/stages/egg/petted.png';
import stageBlueBabyIdle       from '../assets/pets/blue_black/stages/baby/idle.webp';
import stageBlueBabyHappy      from '../assets/pets/blue_black/stages/baby/happy.png';
import stageBlueBabyPetted     from '../assets/pets/blue_black/stages/baby/petted.png';
import stageBlueBabySleep from '../assets/pets/blue_black/stages/baby/sleep.png';
import stageBlueTeenIdle       from '../assets/pets/blue_black/stages/teen/idle.webp';
import stageBlueTeenHappy      from '../assets/pets/blue_black/stages/teen/happy.png';
import stageBlueTeenPetted     from '../assets/pets/blue_black/stages/teen/petted.png';
import stageBlueTeenSleep from '../assets/pets/blue_black/stages/teen/sleep.png';
import stageBlueAdultIdle      from '../assets/pets/blue_black/stages/adult/idle.webp';
import stageBlueAdultHappy     from '../assets/pets/blue_black/stages/adult/happy.png';
import stageBlueAdultPetted    from '../assets/pets/blue_black/stages/adult/petted.png';
import stageBlueAdultSleep from '../assets/pets/blue_black/stages/adult/sleep.png';
import stageBlueMythicIdle     from '../assets/pets/blue_black/stages/mythic/idle.webp';
import stageBlueMythicHappy    from '../assets/pets/blue_black/stages/mythic/happy.png';
import stageBlueMythicPetted   from '../assets/pets/blue_black/stages/mythic/petted.png';
import stageBlueMythicSleep from '../assets/pets/blue_black/stages/mythic/sleep.png';
// Cosmetic overlays (v0.5.1, v0.6.1 expansion)
import hatParty       from '../assets/pets/cosmetics/hats/hat_party.png';
import hatCrown       from '../assets/pets/cosmetics/hats/hat_crown.png';
import hatChef        from '../assets/pets/cosmetics/hats/hat_chef.png';
import hatTop         from '../assets/pets/cosmetics/hats/hat_top.png';
import hatWizard      from '../assets/pets/cosmetics/hats/hat_wizard.png';
import hatBeanie      from '../assets/pets/cosmetics/hats/hat_beanie.png';
import hatCowboy      from '../assets/pets/cosmetics/hats/hat_cowboy.png';
import hatPirate      from '../assets/pets/cosmetics/hats/hat_pirate.png';
import hatViking      from '../assets/pets/cosmetics/hats/hat_viking.png';
import hatPropeller   from '../assets/pets/cosmetics/hats/hat_propeller.png';
import hatCatEars     from '../assets/pets/cosmetics/hats/hat_cat_ears.png';
import hatFoxEars     from '../assets/pets/cosmetics/hats/hat_fox_ears.png';
import hatBunnyEars   from '../assets/pets/cosmetics/hats/hat_bunny_ears.png';
import hatFlowerCrown from '../assets/pets/cosmetics/hats/hat_flower_crown.png';
import hatSanta       from '../assets/pets/cosmetics/hats/hat_santa.png';
import hatSun         from '../assets/pets/cosmetics/hats/hat_sun.png';
import hatBeret       from '../assets/pets/cosmetics/hats/hat_beret.png';
import hatGraduate    from '../assets/pets/cosmetics/hats/hat_graduate.png';
import hatHalo        from '../assets/pets/cosmetics/hats/hat_halo.png';
import hatLaurel      from '../assets/pets/cosmetics/hats/hat_laurel.png';
import particleSparkle  from '../assets/pets/cosmetics/particles/particle_sparkle.webp';
import particleHearts   from '../assets/pets/cosmetics/particles/particle_hearts.webp';
import particleFire     from '../assets/pets/cosmetics/particles/particle_fire.webp';
import particleSnow     from '../assets/pets/cosmetics/particles/particle_snow.webp';
import particleLeaves   from '../assets/pets/cosmetics/particles/particle_leaves.webp';
import particleBlossoms from '../assets/pets/cosmetics/particles/particle_blossoms.webp';
import particleLightning from '../assets/pets/cosmetics/particles/particle_lightning.webp';
import particleMusic    from '../assets/pets/cosmetics/particles/particle_music.webp';
import particleBubbles  from '../assets/pets/cosmetics/particles/particle_bubbles.webp';
import particlePaws     from '../assets/pets/cosmetics/particles/particle_paws.webp';
import particleRainbow  from '../assets/pets/cosmetics/particles/particle_rainbow.webp';
import particleStars    from '../assets/pets/cosmetics/particles/particle_stars.webp';
import bgMeadow         from '../assets/pets/cosmetics/backgrounds/bg_meadow.png';
import bgBeach          from '../assets/pets/cosmetics/backgrounds/bg_beach.png';
import bgSpace          from '../assets/pets/cosmetics/backgrounds/bg_space.png';
import bgForest         from '../assets/pets/cosmetics/backgrounds/bg_forest.png';
import bgAurora         from '../assets/pets/cosmetics/backgrounds/bg_aurora.png';
import plateGold        from '../assets/pets/cosmetics/nameplates/plate_gold.png';
import plateSilver      from '../assets/pets/cosmetics/nameplates/plate_silver.png';
import messDishes      from '../assets/pets/mess/dishes.png';
import messLaundry     from '../assets/pets/mess/laundry.png';
import messCleaning    from '../assets/pets/mess/cleaning.png';
import messTrash       from '../assets/pets/mess/trash.png';
import messCooking     from '../assets/pets/mess/cooking.png';
import messOther       from '../assets/pets/mess/other.png';

const CATEGORY_LABEL = {
  dishes: 'Dishes',
  laundry: 'Laundry',
  cleaning: 'Cleaning',
  trash: 'Trash',
  cooking: 'Cooking',
  upkeep: 'Upkeep',
  other: 'Other',
};

const MESS_IMG = {
  dishes: messDishes,
  laundry: messLaundry,
  cleaning: messCleaning,
  trash: messTrash,
  cooking: messCooking,
  other: messOther,
};

const DESIGNS = ['orange_black', 'blue_black'];

/* ── Seasonal house backgrounds (v0.6.0) ───────────────────────────────────
 * Northern-hemisphere calendar: Mar–May=spring, Jun–Aug=summer,
 * Sep–Nov=autumn, Dec–Feb=winter. Returns one of 'spring'|'summer'|'autumn'|
 * 'winter' for the given Date (defaults to now). */
function getCurrentSeason(now = new Date()) {
  const m = now.getMonth(); // 0-indexed
  if (m >= 2 && m <= 4)  return 'spring';
  if (m >= 5 && m <= 7)  return 'summer';
  if (m >= 8 && m <= 10) return 'autumn';
  return 'winter';
}

// state key uses the same {day|night}{-rain}{-filthy} naming as the asset files
const SEASONAL_BG = {
  spring: {
    'day':                spring_day,
    'day-rain':           spring_dayRain,
    'day-filthy':         spring_dayFilthy,
    'day-rain-filthy':    spring_dayRainFilthy,
    'night':              spring_night,
    'night-rain':         spring_nightRain,
    'night-filthy':       spring_nightFilthy,
    'night-rain-filthy':  spring_nightRainFilthy,
  },
  summer: {
    'day':                summer_day,
    'day-rain':           summer_dayRain,
    'day-filthy':         summer_dayFilthy,
    'day-rain-filthy':    summer_dayRainFilthy,
    'night':              summer_night,
    'night-rain':         summer_nightRain,
    'night-filthy':       summer_nightFilthy,
    'night-rain-filthy':  summer_nightRainFilthy,
  },
  autumn: {
    'day':                autumn_day,
    'day-rain':           autumn_dayRain,
    'day-filthy':         autumn_dayFilthy,
    'day-rain-filthy':    autumn_dayRainFilthy,
    'night':              autumn_night,
    'night-rain':         autumn_nightRain,
    'night-filthy':       autumn_nightFilthy,
    'night-rain-filthy':  autumn_nightRainFilthy,
  },
  winter: {
    'day':                winter_day,
    'day-rain':           winter_dayRain,
    'day-filthy':         winter_dayFilthy,
    'day-rain-filthy':    winter_dayRainFilthy,
    'night':              winter_night,
    'night-rain':         winter_nightRain,
    'night-filthy':       winter_nightFilthy,
    'night-rain-filthy':  winter_nightRainFilthy,
  },
};

// Non-seasonal fallback (used when seasonal asset isn't available — currently never)
const DEFAULT_BG = {
  'day':                houseBgDay,
  'day-rain':           houseBgDayRain,
  'day-filthy':         houseBgDayFilthy,
  'day-rain-filthy':    houseBgDayRainFilthy,
  'night':              houseBgNight,
  'night-rain':         houseBgNightRain,
  'night-filthy':       houseBgNightFilthy,
  'night-rain-filthy':  houseBgNightRainFilthy,
};

function bgStateKey(isDay, isRaining, isFilthy) {
  const parts = [isDay ? 'day' : 'night'];
  if (isRaining) parts.push('rain');
  if (isFilthy)  parts.push('filthy');
  return parts.join('-');
}

function getHouseBackground(isDay, isRaining, isFilthy, season = getCurrentSeason()) {
  const key = bgStateKey(isDay, isRaining, isFilthy);
  return SEASONAL_BG[season]?.[key] || DEFAULT_BG[key] || houseBgDay;
}

const SPRITES = {
  orange_black: { idle: orangeIdle, happy: orangeHappy, sad: orangeSad, petted: orangePetted },
  blue_black:   { idle: blueIdle,   happy: blueHappy,   sad: blueSad,   petted: bluePetted   },
};

// Stage-specific sprites keyed [design][stage][state]. Missing states fall back
// to the base SPRITES map (which only has the adult form for happy/sad/petted).
// `sad` is intentionally not generated per-stage — it falls back gracefully.
const STAGE_SPRITES = {
  orange_black: {
    egg:    { idle: stageOrangeEggIdle,    happy: stageOrangeEggHappy,    petted: stageOrangeEggPetted, sleep: stageOrangeEggIdle },
    baby:   { idle: stageOrangeBabyIdle,   happy: stageOrangeBabyHappy,   petted: stageOrangeBabyPetted, sleep: stageOrangeBabySleep },
    teen:   { idle: stageOrangeTeenIdle,   happy: stageOrangeTeenHappy,   petted: stageOrangeTeenPetted, sleep: stageOrangeTeenSleep },
    adult:  { idle: stageOrangeAdultIdle,  happy: stageOrangeAdultHappy,  petted: stageOrangeAdultPetted, sleep: stageOrangeAdultSleep },
    mythic: { idle: stageOrangeMythicIdle, happy: stageOrangeMythicHappy, petted: stageOrangeMythicPetted, sleep: stageOrangeMythicSleep },
  },
  blue_black: {
    egg:    { idle: stageBlueEggIdle,    happy: stageBlueEggHappy,    petted: stageBlueEggPetted, sleep: stageBlueEggIdle },
    baby:   { idle: stageBlueBabyIdle,   happy: stageBlueBabyHappy,   petted: stageBlueBabyPetted, sleep: stageBlueBabySleep },
    teen:   { idle: stageBlueTeenIdle,   happy: stageBlueTeenHappy,   petted: stageBlueTeenPetted, sleep: stageBlueTeenSleep },
    adult:  { idle: stageBlueAdultIdle,  happy: stageBlueAdultHappy,  petted: stageBlueAdultPetted, sleep: stageBlueAdultSleep },
    mythic: { idle: stageBlueMythicIdle, happy: stageBlueMythicHappy, petted: stageBlueMythicPetted, sleep: stageBlueMythicSleep },
  },
};

// Cosmetic id → image asset. Items without an asset fall back to their emoji
// icon, so adding a catalog entry doesn't require an image to be present.
const COSMETIC_IMG = {
  hat_party:         hatParty,
  hat_crown:         hatCrown,
  hat_chef:          hatChef,
  hat_top:           hatTop,
  hat_wizard:        hatWizard,
  hat_beanie:        hatBeanie,
  hat_cowboy:        hatCowboy,
  hat_pirate:        hatPirate,
  hat_viking:        hatViking,
  hat_propeller:     hatPropeller,
  hat_cat_ears:      hatCatEars,
  hat_fox_ears:      hatFoxEars,
  hat_bunny_ears:    hatBunnyEars,
  hat_flower_crown:  hatFlowerCrown,
  hat_santa:         hatSanta,
  hat_sun:           hatSun,
  hat_beret:         hatBeret,
  hat_graduate:      hatGraduate,
  hat_halo:          hatHalo,
  hat_laurel:        hatLaurel,
  particle_sparkle:  particleSparkle,
  particle_hearts:   particleHearts,
  particle_fire:     particleFire,
  particle_snow:     particleSnow,
  particle_leaves:   particleLeaves,
  particle_blossoms: particleBlossoms,
  particle_lightning: particleLightning,
  particle_music:    particleMusic,
  particle_bubbles:  particleBubbles,
  particle_paws:     particlePaws,
  particle_rainbow:  particleRainbow,
  particle_stars:    particleStars,
  bg_meadow:         bgMeadow,
  bg_beach:          bgBeach,
  bg_space:          bgSpace,
  bg_forest:         bgForest,
  bg_aurora:         bgAurora,
  plate_gold:        plateGold,
  plate_silver:      plateSilver,
};

/* What a pet does between its actions. `rhythm` differs per pet, so they don't
 * all breathe in step. */
function restAnimation(state, celebrating, rhythm) {
  if (celebrating) return 'pet-bounce 0.6s ease-in-out infinite';
  if (state === 'petted') return 'pet-petted 0.5s ease-in-out';
  const offset = `${-1.3 * rhythm}s infinite`;
  if (state === 'sad') return `pet-droop 2.6s ease-in-out ${offset}`;
  const seconds = { happy: 1.6, sleep: 4.6 }[state] || 2.4 + (rhythm % 4) * 0.35;
  return `pet-breathe ${seconds}s ease-in-out ${offset}`;
}

const MOOD_TONE = {
  ecstatic: 'text-emerald-300',
  happy:    'text-emerald-400',
  meh:      'text-amber-400',
  sad:      'text-rose-400',
};

// Sprite sizing class shared by pets and mess piles
const SPRITE_CLS = 'w-[clamp(31px,11.7vw,78px)]';

// Default spots derived from the background image layout.
const DEFAULT_PET_SPOTS = [
  { left: 10, top: 78 },   // on the rug
  { left: 28, top: 75 },   // in front of bookshelf
  { left: 42, top: 74 },   // center floor (sunlight patch)
  { left: 56, top: 78 },   // right of center floor
  { left: 72, top: 72 },   // by the fireplace
  { left: 85, top: 80 },   // on the pet bed
  { left: 46, top: 64 },   // at ladder base
  { left: 18, top: 52 },   // on the windowsill
  { left: 62, top: 24 },   // up in the loft
  { left: 78, top: 86 },   // by the water bowl
  { left: 6,  top: 86 },   // on the floor pillow
];

const DEFAULT_MESS_SPOTS = [
  { left: 3,  top: 82 },   // left wall floor
  { left: 15, top: 60 },   // below the window
  { left: 30, top: 42 },   // top of bookshelf
  { left: 48, top: 20 },   // upper ladder / loft rail
  { left: 86, top: 44 },   // right wall near lantern
  { left: 92, top: 76 },   // fireplace hearth edge
  { left: 92, top: 90 },   // bottom-right corner
  { left: 4,  top: 92 },   // bottom-left corner
  { left: 55, top: 10 },   // near string lights
  { left: 80, top: 38 },   // above fireplace mantle
];

function shuffle(arr) {
  const a = [...arr];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/* ── Shared small components ──────────────────────────────────────────────── */

function Bar({ value, label, color }) {
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs text-gray-400">
        <span>{label}</span>
        <span>{value}/100</span>
      </div>
      <div className="bg-gray-700 h-3 rounded-full overflow-hidden">
        <div className={`${color} h-full transition-all duration-500`}
             style={{ width: `${value}%` }} />
      </div>
    </div>
  );
}

function SpriteFrame({ design, state, stage, className = '', style = {} }) {
  // Pick the stage+state sprite when available, otherwise fall back to the
  // base SPRITES map (which only has the adult-form happy/sad/petted).
  const stageSrc = stage && STAGE_SPRITES[design]?.[stage]?.[state];
  const src = stageSrc
    || SPRITES[design]?.[state]
    || SPRITES.orange_black.idle;
  return (
    <img
      key={`${design}-${state}-${stage || ''}`}
      src={src}
      alt=""
      className={`pixelated ${className}`}
      style={{ objectFit: 'contain', ...style }}
    />
  );
}

function StaticPreview({ design, stage, size = 48 }) {
  const src =
    (stage && STAGE_SPRITES[design]?.[stage]?.idle)
    || SPRITES[design]?.idle
    || SPRITES.orange_black.idle;
  return (
    <img
      src={src}
      alt=""
      width={size}
      height={size}
      className="pixelated"
      style={{ width: `${size}px`, height: `${size}px`, objectFit: 'contain' }}
    />
  );
}

/* Wraps a SpriteFrame with equipped-cosmetic overlays (hat on top, particle
 * orbiting around). Falls back to nothing when no cosmetics are equipped.
 *
 * Layout: outer wrapper carries the optional flip; inner wrapper carries the
 * shared `animation` so the body, hat, and particle move together. Keeping
 * flip and animation on separate elements avoids the
 * CSS-animation-vs-inline-transform conflict. */
// Where the feet are in each stage's pictures, from the top, and how wide its shadow is
const FEET = { egg: 0.82, baby: 0.82, teen: 0.93, adult: 0.91, mythic: 0.89 };
const SHADOW_WIDTH = { egg: '40%', baby: '50%', teen: '55%', adult: '60%', mythic: '65%' };

function PetWithCosmetics({ design, state, stage, equipped, flip, animation, shadow, className = '' }) {
  const hat = equipped?.hat;
  const particle = equipped?.particle;
  const hatImg = hat && COSMETIC_IMG[hat.id];
  const particleImg = particle && COSMETIC_IMG[particle.id];

  return (
    <div
      className={`relative inline-block ${className}`}
      style={flip ? { transform: 'scaleX(-1)' } : undefined}
    >
      {shadow !== undefined && FEET[stage] && (
        <span
          aria-hidden
          className="absolute inset-x-0 mx-auto rounded-[50%] bg-black/30 pointer-events-none"
          style={{
            width: SHADOW_WIDTH[stage], height: '7%', bottom: `${(1 - FEET[stage]) * 100 - 3.5}%`,
            animation: shadow || undefined,
          }}
        />
      )}
      <div
        className="relative"
        style={{ animation, transformOrigin: '50% 90%', '--head': headSide(design, stage, state) }}
      >
        {/* Particle effect — behind the pet, moves with it via the shared wrapper animation */}
        {particle && (
          particleImg ? (
            <img
              src={particleImg}
              alt=""
              className="pixelated absolute inset-0 w-full h-full pointer-events-none opacity-90"
              style={{ objectFit: 'contain' }}
            />
          ) : (
            <span className="absolute inset-0 flex items-start justify-end text-base pointer-events-none">
              {particle.icon || '✨'}
            </span>
          )
        )}
        <SpriteFrame
          design={design}
          state={state}
          stage={stage}
          className="relative w-full block"
        />
        {/* Hat overlay — sits on the head of this sprite, rides the animation */}
        {hat && (
          <div
            data-keep-clear
            className="absolute pointer-events-none"
            style={hatBox(design, stage, state, hat.id)}
          >
            {hatImg ? (
              <img
                src={hatImg}
                alt=""
                className="pixelated w-full"
                style={{ objectFit: 'contain' }}
              />
            ) : (
              <span className="text-lg leading-none">{hat.icon || '👑'}</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function stateFor(pet, celebrating, pettedId) {
  if (pettedId === pet.person_id) return 'petted';
  if (celebrating) return 'happy';
  if (pet.last_bump_at) {
    // SQLite CURRENT_TIMESTAMP is UTC without a timezone suffix — append Z before parsing
    const bumpedAt = new Date(pet.last_bump_at.replace(' ', 'T') + 'Z');
    if (Date.now() - bumpedAt.getTime() < 60 * 60 * 1000) return 'happy';
  }
  if (pet.mood === 'sad') return 'sad';
  return 'idle';
}

/* ── Mess pile (single large image + count badge) ─────────────────────────── */

function MessPile({ category, spot }) {
  const src = MESS_IMG[category] || MESS_IMG.other;
  return (
    <div
      className="absolute pointer-events-none"
      style={{
        left: `${spot.left}%`,
        top: `${spot.top}%`,
        transform: 'translate(-50%, -100%)',
      }}
    >
      <img
        src={src}
        alt=""
        className={`${SPRITE_CLS} pixelated animate-[mess-jitter_2.4s_ease-in-out_infinite]`}
      />
    </div>
  );
}

/* ── Paintings ────────────────────────────────────────────────────────────── */

/* A new painting, lying about until somebody picks it up. */
function LoosePaper({ painting, spot: [left, top, turn], onPickUp }) {
  return (
    <button type="button" onClick={onPickUp} aria-label={`Pick up the painting ${painting.title}`}
            title="Pick up" className="absolute w-[15%] p-[2%] -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${left}%`, top: `${top}%` }}>
      {/* tilted back, so it lies on the floor */}
      <img src={api.paintingUrl(painting.id)} alt="" className="w-full shadow-md"
           style={{ transform: `rotateX(48deg) rotate(${turn}deg)` }} />
    </button>
  );
}

/* The framed painting, on the free wall right of the ladder. */
function WallFrame({ painting, isDay, onOpen }) {
  return (
    <button type="button" onClick={onOpen} aria-label={`Look at the painting ${painting.title}`} title={painting.title}
            className="absolute left-[72.5%] top-[46%] w-[11%] -translate-x-1/2 -translate-y-1/2">
      <img src={api.paintingUrl(painting.id)} alt=""
           className={`w-full border-[3px] border-amber-950 shadow-lg ${isDay ? '' : 'brightness-75'}`} />
    </button>
  );
}

/* ── Thought bubble ───────────────────────────────────────────────────────── */

const THOUGHT_MS = 8000;
const HOBBY_LINE_MS = 120_000; // how long a hobby's line stays among the thoughts

/* One thought at a time, the pets taking turns, so bubbles never cover each
 * other. Everything marked data-keep-clear in the scene is left visible. */
function ThoughtBubble({ sceneRef, thinkers }) {
  const ref = useRef(null);
  const [turn, setTurn] = useState(0);
  const [pos, setPos] = useState(null);
  const { person_id: petId, name, thought, icon = '💭' } = thinkers[turn % thinkers.length];

  useEffect(() => {
    const id = setInterval(() => setTurn(t => t + 1), THOUGHT_MS);
    return () => clearInterval(id);
  }, []);

  const place = useCallback(() => {
    const scene = sceneRef.current;
    const petEl = scene?.querySelector(`[data-pet="${CSS.escape(petId)}"]`);
    if (!petEl || !ref.current) return;
    // Nothing to say while asleep or on the way somewhere
    if (petEl.dataset.asleep || petEl.getAnimations().length > 0) {
      setPos(null);
      return;
    }
    const pet = petEl.getBoundingClientRect();
    const origin = scene.getBoundingClientRect();
    const inScene = (r) => ({
      left: r.left - origin.left, top: r.top - origin.top, width: r.width, height: r.height,
    });
    // Hats stick out above the sprite
    const head = { x: pet.left + pet.width / 2 - origin.left, y: pet.top - pet.height * 0.12 - origin.top };
    const keepClear = [...scene.querySelectorAll('[data-keep-clear]')]
      .map(el => inScene(el.getBoundingClientRect()));
    const bubble = ref.current;
    let best = null;
    // A phone's scene is tight: a wider or narrower bubble may still fit
    for (const maxWidth of origin.width < 450 ? [130, 160, 200, 110, 90] : [190]) {
      bubble.style.maxWidth = `${maxWidth}px`;
      const size = { width: bubble.offsetWidth, height: bubble.offsetHeight };
      const spot = placeBubble(size, origin, head, keepClear);
      if (!best || spot.hidden < best.hidden) best = { ...spot, maxWidth };
      if (best.hidden === 0) break;
    }
    bubble.style.maxWidth = `${best.maxWidth}px`;
    setPos(prev => (
      prev?.left === best.left && prev.top === best.top && prev.maxWidth === best.maxWidth ? prev : best
    ));
  }, [sceneRef, petId]);

  // After every render: pets and nameplates move when the parent re-renders
  useLayoutEffect(place);
  // Sprites have no height until they load, and the scene scales with the window
  useEffect(() => {
    const scene = sceneRef.current;
    // Roaming pets: their left and top are CSS transitions
    const onMove = (e) => { if (e.target.dataset.pet) place(); };
    scene?.addEventListener('load', place, true);
    scene?.addEventListener('transitionrun', onMove);
    scene?.addEventListener('transitionend', onMove);
    window.addEventListener('resize', place);
    return () => {
      scene?.removeEventListener('load', place, true);
      scene?.removeEventListener('transitionrun', onMove);
      scene?.removeEventListener('transitionend', onMove);
      window.removeEventListener('resize', place);
    };
  }, [sceneRef, place]);

  return (
    <div
      ref={ref}
      className="absolute z-[26] w-max pointer-events-none
                 bg-gray-900/85 text-gray-100 rounded-xl px-2 py-1 text-[10px] sm:text-xs leading-snug"
      style={pos
        ? { left: pos.left, top: pos.top, maxWidth: pos.maxWidth }
        : { left: 0, top: 0, visibility: 'hidden' }}
    >
      <span className="font-semibold text-orange-400">{name}</span> {icon} {thought}
    </div>
  );
}

/* ── The pets in the house ────────────────────────────────────────────────── */

const ARRIVAL_MS = 10 * 60_000;
// arrivals greeted and rituals kept, so a reload doesn't play them again
const REMEMBER_KEY = 'chores.pets.remembered';
const readRemembered = () => {
  try { return JSON.parse(localStorage.getItem(REMEMBER_KEY)) || {}; } catch { return {}; }
};
// When the pet's person came home in the last few minutes (pet_senses.py), else null
const arrivedAt = (mind) => {
  if (!mind?.owner_home || !mind.owner_since) return null;
  const at = Date.parse(`${mind.owner_since.replace(' ', 'T')}Z`);
  return Date.now() - at < ARRIVAL_MS ? at : null;
};

/* Draws the pets and lets them live: see petLife.js for what they do and when.
 * Kept apart from the scene, so their every move doesn't redraw all of it. */
function LivingPets({
  sceneRef, pets, spots, places, messes, meeting, house, rituals, myId, celebratingId, pettedId, pettedKey, petName,
  onPetClick, onHobby,
}) {
  const [life, setLife] = useState(readRemembered);
  const kept = JSON.stringify(remembrance(life));
  useEffect(() => {
    try { localStorage.setItem(REMEMBER_KEY, kept); } catch { /* private mode: replays after a reload */ }
  }, [kept]);
  const residents = pets.map(pet => ({
    id: pet.person_id,
    stage: pet.stage,
    state: stateFor(pet, pet.person_id === celebratingId, pettedId),
    celebrating: pet.person_id === celebratingId,
    tricks: pet.mind?.tricks || [],
    friends: pet.mind?.friends || {},
    hobbies: pet.mind?.hobbies || [],
    feelings: pet.mind?.feelings,
    arrivedAt: arrivedAt(pet.mind),
  }));
  const latest = useRef({});
  Object.assign(latest.current, { residents, spots, places, messes, meeting, house, rituals, myId });
  const tickRef = useRef();

  useLayoutEffect(() => {
    const lessMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const tick = () => {
      if (document.visibilityState !== 'visible') return;
      const { call, ...world } = latest.current;
      latest.current.call = null;
      const clock = new Date();
      setLife(prev => step(prev, world.residents, world.spots, {
        now: Date.now(),
        hour: clock.getHours() + clock.getMinutes() / 60,
        still: lessMotion.matches,
        places: world.places,
        messes: world.messes,
        pointer: world.pointer,
        call,
        meeting: world.meeting,
        house: world.house || {},
        rituals: world.rituals || [],
      }));
    };
    tickRef.current = tick;
    tick();
    const id = setInterval(tick, 500);
    return () => clearInterval(id);
  }, []);

  // A pet finishing a hobby: once per time it does it
  const hobbySeen = useRef({});
  useEffect(() => {
    Object.entries(life).forEach(([id, me]) => {
      if (!me.did || hobbySeen.current[id] === me.did.at) return;
      hobbySeen.current[id] = me.did.at;
      onHobby?.(id, me.did);
    });
  }, [life, onHobby]);

  // The mouse over the scene, and a tap on the floor to call your pet over
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return undefined;
    const inScene = (e) => {
      const r = scene.getBoundingClientRect();
      return { left: ((e.clientX - r.left) / r.width) * 100, top: ((e.clientY - r.top) / r.height) * 100 };
    };
    const onMove = (e) => { if (e.pointerType === 'mouse') latest.current.pointer = inScene(e); };
    const onLeave = () => { latest.current.pointer = null; };
    const onClick = (e) => {
      if (e.target.closest('button, a, input, [data-pet]')) return;
      latest.current.call = { id: latest.current.myId, ...standingPlace(inScene(e)), at: Date.now() };
      tickRef.current();
    };
    scene.addEventListener('pointermove', onMove);
    scene.addEventListener('pointerleave', onLeave);
    scene.addEventListener('click', onClick);
    return () => {
      scene.removeEventListener('pointermove', onMove);
      scene.removeEventListener('pointerleave', onLeave);
      scene.removeEventListener('click', onClick);
    };
  }, [sceneRef]);

  return pets.map((pet, i) => {
    const me = life[pet.person_id];
    // first paint, before the first tick: nothing, or only what readRemembered() kept
    if (me?.until === undefined) return null;
    const spot = positionOf(me, spots);
    const design = DESIGNS.includes(pet.pet_design) ? pet.pet_design : 'orange_black';
    const state = me.asleep ? 'sleep' : residents[i].state;
    const celebrating = pet.person_id === celebratingId;
    const trip = `${tripMs(me)}ms linear`;
    const personName = petName(pet);

    return (
      <div
        key={pet.person_id}
        data-pet={pet.person_id}
        data-asleep={me.asleep || undefined}
        data-keep-clear
        className="absolute group"
        style={{
          left: `${spot.left}%`,
          top: `${spot.top}%`,
          transform: 'translate(-50%, -100%)',
          transition: `left ${trip}, top ${trip}`,
          zIndex: Math.round(spot.top / 5), // whoever stands lower is nearer
        }}
      >
        <div className="relative">
          <button
            type="button"
            onClick={() => onPetClick(pet.person_id)}
            className="block rounded transition-all hover:bg-white/10"
            title={personName}
          >
            <PetWithCosmetics
              design={design}
              state={state}
              stage={pet.stage}
              equipped={pet.equipped}
              flip={isMirrored(design, pet.stage, state, me.facesLeft)}
              animation={(!celebrating && state !== 'petted' && actionAnimation(me))
                || restAnimation(state, celebrating, i)}
              shadow={(celebrating ? 'pet-shadow-hop 0.6s ease-in-out infinite' : shadowAnimation(me)) || ''}
              className={SPRITE_CLS}
            />
          </button>
          {me.emote && (
            <span
              key={me.emoteAt}
              className="absolute left-1/2 bottom-[88%] text-sm sm:text-lg leading-none pointer-events-none opacity-0
                         animate-[pet-emote_1.8s_ease-out_forwards]"
            >
              {me.emote}
            </span>
          )}
          {me.asleep && (
            <span className="absolute -top-1 right-0 text-xs sm:text-base pointer-events-none animate-[pet-snore_3.5s_ease-in-out_infinite]">💤</span>
          )}
          <div data-keep-clear className="absolute top-full left-1/2 -translate-x-1/2 mt-0.5 pointer-events-none
                          opacity-100 sm:opacity-0 sm:group-hover:opacity-100 transition-opacity">
            <span className="text-[9px] sm:text-[10px] bg-gray-900/80 px-1.5 py-0.5 rounded text-gray-200 whitespace-nowrap">
              {personName}
            </span>
          </div>
          {pet.person_id === pettedId && (
            <div key={pettedKey} className="absolute inset-x-0 bottom-full pointer-events-none flex justify-center gap-2">
              <span className="text-lg animate-[heart-float_1s_ease-out_0.1s_forwards] opacity-0">❤️</span>
              <span className="text-sm animate-[heart-float_1s_ease-out_0.3s_forwards] opacity-0" style={{ marginLeft: '-6px', marginTop: '4px' }}>❤️</span>
              <span className="text-base animate-[heart-float_1s_ease-out_0s_forwards] opacity-0" style={{ marginLeft: '-4px' }}>❤️</span>
            </div>
          )}
        </div>
      </div>
    );
  });
}

/* ── Edit-mode ghost sprite (draggable) ───────────────────────────────────── */

function Ghost({ spot, type, index, onDragStart }) {
  const isPet = type === 'pet';
  const src = isPet ? orangeIdle : messOther;
  const badge = isPet ? `🐾 ${index + 1}` : `🗑️ ${index + 1}`;
  const badgeCls = isPet
    ? 'bg-blue-900/70 text-blue-300'
    : 'bg-rose-900/70 text-rose-300';

  return (
    <div
      className="absolute z-20 cursor-grab active:cursor-grabbing select-none touch-none"
      style={{
        left: `${spot.left}%`,
        top: `${spot.top}%`,
        transform: 'translate(-50%, -100%)',
      }}
      onPointerDown={e => { e.preventDefault(); onDragStart(e, type, index); }}
    >
      <div className="relative pointer-events-none">
        <img
          src={src}
          alt=""
          className={`${SPRITE_CLS} pixelated opacity-40 grayscale`}
        />
        <span className={`absolute -top-4 left-1/2 -translate-x-1/2 whitespace-nowrap text-[9px] px-1.5 py-0.5 rounded ${badgeCls}`}>
          {badge}
        </span>
      </div>
    </div>
  );
}

/* ── Household shared summary ─────────────────────────────────────────────── */

function HouseholdShared({ shared }) {
  const nonZero = Object.entries(shared.mess_counts).filter(([, v]) => v > 0);
  return (
    <div className="bg-gray-800 rounded-lg p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-300">🏡 Common area</h3>
        <span className="text-xs text-gray-500">Unclaimed + all overdue</span>
      </div>
      {nonZero.length === 0 ? (
        <p className="text-sm text-gray-500">All clean. Nice.</p>
      ) : (
        <div className="flex flex-wrap gap-2">
          {nonZero.map(([cat, v]) => (
            <span key={cat} className="bg-gray-700 rounded-full px-3 py-1 text-xs flex items-center gap-1">
              <img src={MESS_IMG[cat] || MESS_IMG.other} alt="" className="w-4 h-4 pixelated" />
              <span className="text-gray-300">{CATEGORY_LABEL[cat]}</span>
              <span className="text-amber-400 font-bold">×{v}</span>
            </span>
          ))}
        </div>
      )}
      <Bar value={shared.cleanliness} label="🛁 Shared cleanliness" color="bg-sky-500" />
    </div>
  );
}

/* ── Toggle switch ────────────────────────────────────────────────────────── */

function Toggle({ checked, onChange, label }) {
  return (
    <label className="flex items-center gap-2 cursor-pointer select-none">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative w-10 h-5 rounded-full transition-colors ${checked ? 'bg-amber-500' : 'bg-gray-600'}`}
      >
        <span className={`absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full transition-transform ${checked ? 'translate-x-5' : ''}`} />
      </button>
      <span className="text-xs text-gray-300">{label}</span>
    </label>
  );
}

/* ══════════════════════════════════════════════════════════════════════════════
   Main Pet component
   ══════════════════════════════════════════════════════════════════════════════ */

export default function Pet({ activePerson, persons = [], isHouseholdMode, setActivePerson }) {
  const sceneRef = useRef(null);

  const [household, setHousehold] = useState(null);
  // What each pet said when it last did a hobby: { [person_id]: { line, emoji, at } }
  const [hobbyLines, setHobbyLines] = useState({});
  const householdRef = useRef(null);
  householdRef.current = household;
  const handleHobby = useCallback((personId, did) => {
    const hobby = householdRef.current?.pets?.find(p => p.person_id === personId)
      ?.mind?.hobbies?.find(h => h.id === did.hobby);
    if (!hobby) return;
    api.petHobbyDone(personId, hobby.id).catch(() => {}); // only counts once an hour anyway
    if (did.line) setHobbyLines(prev => ({ ...prev, [personId]: { line: did.line, emoji: hobby.emoji, at: Date.now() } }));
  }, []);
  const [celebratingId, setCelebratingId] = useState(null);
  const celebrateTimer = useRef(null);
  const [pettedId, setPettedId] = useState(null);
  const [pettedKey, setPettedKey] = useState(0);
  const pettedTimer = useRef(null);

  // viewedPerson tracks whose stats are shown in the pet tab.
  // It defaults to activePerson but can be changed locally by clicking other pets
  // without affecting the global activePerson used by chores/settings.
  const [viewedPerson, setViewedPerson] = useState(activePerson);
  useEffect(() => { setViewedPerson(activePerson); }, [activePerson]);

  // Spot state: loaded from backend (fixed) or shuffled defaults (random)
  const [spots, setSpots] = useState(null);        // { pet: [...], mess: [...] }
  const [spotsLoaded, setSpotsLoaded] = useState(false);

  // Edit mode
  const [editMode, setEditMode] = useState(false);
  const [editDraft, setEditDraft] = useState(null); // working copy during edit
  const [dragging, setDragging] = useState(null);   // { type: 'pet'|'mess', index }

  // Day/night background + rain
  const [isDay, setIsDay] = useState(true);
  const [isRaining, setIsRaining] = useState(false);

  // v0.4.3 sub-tab: house | shop | wardrobe
  const [subTab, setSubTab] = useState('house');

  const [zoomed, setZoomed] = useState(null); // the painting shown large
  const [jarOpen, setJarOpen] = useState(false);

  // v0.7.0 — placed nameplates (one per household member, visible to all)
  const [placedNameplates, setPlacedNameplates] = useState([]);

  const personsById = useMemo(
    () => new Map(persons.map(p => [p.entity_id, p])),
    [persons],
  );

  /* ── Load sun state (on mount + every 5 min) ───────────────────────────── */
  useEffect(() => {
    const fetchSun = () => api.getSunState().then(d => { setIsDay(d.is_day); setIsRaining(d.is_raining); }).catch(() => {});
    fetchSun();
    const id = setInterval(fetchSun, 5 * 60 * 1000);
    return () => clearInterval(id);
  }, []);

  /* ── Preload the sprites of the pets in the house so swaps are instant ─── */
  const preload = preloadUrls(household?.pets, {
    sprites: SPRITES, stageSprites: STAGE_SPRITES, cosmeticImg: COSMETIC_IMG,
  }).join('\n');
  useEffect(() => {
    if (preload) preload.split('\n').forEach(src => { const img = new Image(); img.src = src; });
  }, [preload]);

  /* ── Load saved layout (once on mount) ─────────────────────────────────── */
  useEffect(() => {
    api.getLayout()
      .then(saved => {
        if (saved?.pet_spots?.length && saved?.mess_spots?.length) {
          setSpots({ pet: shuffle(saved.pet_spots), mess: shuffle(saved.mess_spots) });
        } else {
          setSpots({ pet: shuffle(DEFAULT_PET_SPOTS), mess: shuffle(DEFAULT_MESS_SPOTS) });
        }
      })
      .catch(() => {
        setSpots({ pet: shuffle(DEFAULT_PET_SPOTS), mess: shuffle(DEFAULT_MESS_SPOTS) });
      })
      .finally(() => setSpotsLoaded(true));
  }, []);

  /* ── Load household data ───────────────────────────────────────────────── */
  const load = useCallback(async () => {
    try {
      const data = await api.getHouseholdPets();
      setHousehold(data);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    let cancelled = false;
    const id = setInterval(() => {
      if (!cancelled && document.visibilityState === 'visible') load();
    }, 10000);
    return () => { cancelled = true; clearInterval(id); };
  }, [load]);

  /* ── Load placed nameplates (every 10s + on mount) ─────────────────────── */
  const loadNameplates = useCallback(async () => {
    try {
      const rows = await api.getPlacedNameplates();
      setPlacedNameplates(rows || []);
    } catch { /* ignore */ }
  }, []);
  useEffect(() => { loadNameplates(); }, [loadNameplates]);
  useEffect(() => {
    let cancelled = false;
    const id = setInterval(() => {
      if (!cancelled && document.visibilityState === 'visible') loadNameplates();
    }, 10000);
    return () => { cancelled = true; clearInterval(id); };
  }, [loadNameplates]);

  /* ── Drag handler for the current user's placed nameplate ──────────────── */
  const startDragNameplate = useCallback((e, np) => {
    if (np.person_id !== activePerson) return;
    e.preventDefault();
    const sceneEl = sceneRef.current;
    if (!sceneEl) return;
    let latest = { ...np };
    const updatePos = (clientX, clientY) => {
      const rect = sceneEl.getBoundingClientRect();
      const x = Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100));
      const y = Math.max(0, Math.min(100, ((clientY - rect.top) / rect.height) * 100));
      latest = { ...latest, x, y };
      // Optimistic local update so the user sees the nameplate follow the cursor
      setPlacedNameplates((prev) => prev.map((p) =>
        p.person_id === np.person_id ? { ...p, x, y } : p,
      ));
    };
    const onMove = (ev) => updatePos(ev.clientX, ev.clientY);
    const onTouchMove = (ev) => {
      if (ev.touches[0]) { ev.preventDefault(); updatePos(ev.touches[0].clientX, ev.touches[0].clientY); }
    };
    const cleanup = () => {
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      document.removeEventListener('touchmove', onTouchMove);
      document.removeEventListener('touchend', onUp);
    };
    const onUp = async () => {
      cleanup();
      try {
        await api.placeNameplate(latest.person_id, latest.cosmetic_id, latest.x, latest.y);
      } catch (err) {
        // Revert by reloading from backend
        loadNameplates();
      }
    };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
    document.addEventListener('touchmove', onTouchMove, { passive: false });
    document.addEventListener('touchend', onUp);
  }, [activePerson, loadNameplates]);

  const handlePlaceMyNameplate = useCallback(async () => {
    const equipped = household?.pets?.find((p) => p.person_id === activePerson)?.equipped?.nameplate;
    if (!equipped?.id) return;
    try {
      await api.placeNameplate(activePerson, equipped.id, 50, 50);
      loadNameplates();
    } catch { /* ignore */ }
  }, [activePerson, household, loadNameplates]);

  const handleRemoveMyNameplate = useCallback(async () => {
    try {
      await api.removeNameplate(activePerson);
      loadNameplates();
    } catch { /* ignore */ }
  }, [activePerson, loadNameplates]);

  /* ── Chore-completion celebration ──────────────────────────────────────── */
  useEffect(() => {
    const onCompleted = (e) => {
      const { person_id } = e.detail || {};
      if (person_id) {
        setCelebratingId(person_id);
        if (celebrateTimer.current) clearTimeout(celebrateTimer.current);
        celebrateTimer.current = setTimeout(() => setCelebratingId(null), 1300);
      }
      setTimeout(load, 800);
    };
    window.addEventListener('chore-completed', onCompleted);
    return () => window.removeEventListener('chore-completed', onCompleted);
  }, [load]);

  /* ── Drag-and-drop (document-level listeners while dragging) ───────────── */
  useEffect(() => {
    if (!dragging) return;
    const handleMove = (e) => {
      e.preventDefault();
      const rect = sceneRef.current?.getBoundingClientRect();
      if (!rect) return;
      const left = Math.max(2, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100));
      const top = Math.max(2, Math.min(98, ((e.clientY - rect.top) / rect.height) * 100));
      setEditDraft(prev => {
        if (!prev) return prev;
        const key = dragging.type;
        const arr = [...prev[key]];
        arr[dragging.index] = { left: Math.round(left * 10) / 10, top: Math.round(top * 10) / 10 };
        return { ...prev, [key]: arr };
      });
    };
    const handleUp = () => setDragging(null);
    document.addEventListener('pointermove', handleMove, { passive: false });
    document.addEventListener('pointerup', handleUp);
    return () => {
      document.removeEventListener('pointermove', handleMove);
      document.removeEventListener('pointerup', handleUp);
    };
  }, [dragging]);

  /* ── Edit mode actions ─────────────────────────────────────────────────── */
  const enterEdit = () => {
    if (!spots) return;
    setEditDraft({ pet: spots.pet.map(s => ({ ...s })), mess: spots.mess.map(s => ({ ...s })) });
    setEditMode(true);
  };

  const saveEdit = async () => {
    if (editDraft) {
      setSpots(editDraft);
      try { await api.saveLayout({ pet_spots: editDraft.pet, mess_spots: editDraft.mess }); } catch { /* ok */ }
    }
    setEditMode(false);
    setEditDraft(null);
    setDragging(null);
  };

  const cancelEdit = () => {
    setEditMode(false);
    setEditDraft(null);
    setDragging(null);
  };

  const resetToDefaults = async () => {
    const fresh = { pet: shuffle(DEFAULT_PET_SPOTS), mess: shuffle(DEFAULT_MESS_SPOTS) };
    setSpots(fresh);
    setEditDraft(null);
    setEditMode(false);
    setDragging(null);
    try { await api.deleteLayout(); } catch { /* ok */ }
  };

  /* ── Pet click ─────────────────────────────────────────────────────────── */
  const handlePetClick = (personId) => {
    if (editMode) return;
    setPettedId(personId);
    setPettedKey(k => k + 1);
    clearTimeout(pettedTimer.current);
    pettedTimer.current = setTimeout(() => setPettedId(null), 3000);
    // Always update local viewed pet — never change global activePerson
    setViewedPerson(personId);
  };

  const paintingView = (p, opener, caption) => setZoomed({
    src: api.paintingUrl(p.id), alt: p.title, opener, caption: `${p.title} · ${caption}`,
  });
  const pickUp = async (painting) => {
    try {
      await api.pickUpPainting(painting.id);
      paintingView(painting, null, 'now in the gallery');
    } catch { /* it stays on the floor */ }
    load();
  };

  /* ── Derived data ──────────────────────────────────────────────────────── */
  const displaySpots = editMode && editDraft ? editDraft : spots;
  const myPet = household?.pets?.find(p => p.person_id === viewedPerson);
  const petName = (pet) => pet.pet_name || personsById.get(pet.person_id)?.name || pet.person_id;
  const nameOf = (id) => petName(household?.pets?.find(p => p.person_id === id) || { person_id: id });
  const alive = !!household?.pets?.some(p => p.mind); // the AI is set up
  // Pets out exploring are not in the house
  const atHome = (household?.pets || []).filter(p => !p.mind?.away);
  const homeIds = new Set(atHome.map(p => p.person_id));
  // The latest talk between two pets at home, line by line, then everyone's thoughts
  const talk = household?.talks?.find(t => homeIds.has(t.a) && homeIds.has(t.b));
  const byPerson = new Map(atHome.map(p => [p.person_id, p]));
  const thinkers = [
    ...Object.entries(hobbyLines)
      .filter(([id, h]) => homeIds.has(id) && Date.now() - h.at < HOBBY_LINE_MS)
      .map(([id, h]) => ({ person_id: id, name: petName(byPerson.get(id)), thought: h.line, icon: h.emoji })),
    ...(talk?.lines || []).map(line => ({
      person_id: line.person_id, name: petName(byPerson.get(line.person_id)), thought: line.text, icon: '💬',
    })),
    ...atHome.filter(p => p.mind?.thought)
      .map(p => ({ person_id: p.person_id, name: petName(p), thought: p.mind.thought })),
  ];
  const meeting = talk && { a: talk.a, b: talk.b, key: talk.id };
  const unread = household?.pets?.find(p => p.person_id === activePerson)?.mind?.unread > 0;
  const activeMessCategories = household
    ? Object.entries(household.shared.mess_counts).filter(([, v]) => v > 0)
    : [];

  // Where the mess piles stand, and the places in the room
  const messSpots = displaySpots
    ? activeMessCategories.flatMap(([, count]) => Array(count).fill(0))
      .map((_, i) => displaySpots.mess[i % displaySpots.mess.length])
    : [];
  const places = landmarks({
    season: getCurrentSeason(), isDay, isRaining, theme: myPet?.equipped?.background?.id,
  });

  if (!spotsLoaded) return <div className="text-gray-400 text-sm">Loading…</div>;

  /* ── Tab strip (House / Chat / Gallery / Shop / Wardrobe) ───────────────────────────────── */
  const tabStrip = (
    <div className="flex gap-1 bg-gray-800 rounded-xl p-1 text-xs sm:text-sm">
      {[
        { id: 'house', label: '🏠 House' },
        ...(alive ? [{ id: 'chat', label: '💬 Chat', dot: unread }] : []),
        ...(alive ? [{ id: 'gallery', label: '🖼️ Gallery' }] : []),
        { id: 'shop', label: '🛒 Shop' },
        { id: 'wardrobe', label: '👕 Wardrobe' },
      ].map(t => (
        <button
          key={t.id}
          onClick={() => setSubTab(t.id)}
          className={`flex-1 rounded-lg px-1 sm:px-3 py-1.5 transition-colors ${
            subTab === t.id
              ? 'bg-orange-500 text-white'
              : 'text-gray-300 hover:bg-gray-700'
          }`}
        >
          {t.label}
          {t.dot && (
            <span role="img" aria-label="unread message"
                  className="inline-block w-2 h-2 ml-1 rounded-full bg-red-500 align-middle" />
          )}
        </button>
      ))}
    </div>
  );

  if (subTab === 'chat' && alive) {
    const pet = myPet || household.pets[0];
    return (
      <div className="space-y-4 max-w-2xl mx-auto">
        {tabStrip}
        <div className="flex flex-wrap gap-2">
          {household.pets.map(p => (
            <button
              key={p.person_id}
              type="button"
              aria-pressed={p.person_id === pet.person_id}
              onClick={() => setViewedPerson(p.person_id)}
              className={`flex items-center gap-2 rounded-xl px-3 py-1.5 text-sm ${
                p.person_id === pet.person_id ? 'bg-gray-700 text-white' : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
              }`}
            >
              <StaticPreview design={p.pet_design} stage={p.stage} size={24} />
              {petName(p)}
            </button>
          ))}
        </div>
        <PetChat key={pet.person_id} pet={pet} petName={petName(pet)}
                 activePerson={activePerson} onChange={load} />
      </div>
    );
  }

  if (subTab === 'gallery' && alive) {
    return (
      <div className="space-y-4 max-w-3xl mx-auto">
        {tabStrip}
        <PetGallery nameOf={nameOf} onFloor={household.floor_paintings.length} onChange={load} />
      </div>
    );
  }

  if (subTab !== 'house') {
    return (
      <div className="space-y-4 max-w-3xl mx-auto">
        {tabStrip}
        <PetShop
          // your own shop, whichever pet you last tapped; on a shared screen, the tapped pet's
          personId={activePerson || viewedPerson}
          viewMode={subTab}
          onChange={load}
        />
      </div>
    );
  }

  /* ── Render ────────────────────────────────────────────────────────────── */
  return (
    <div className="space-y-4 max-w-2xl mx-auto">

      {tabStrip}
      {zoomed && <PictureZoom {...zoomed} onClose={() => setZoomed(null)} />}

      {/* Toggle bar */}
      <div className="flex items-center justify-between">
        <Toggle
          checked={editMode}
          onChange={v => v ? enterEdit() : saveEdit()}
          label="Change placement"
        />
        {editMode && (
          <div className="flex gap-2">
            <button onClick={resetToDefaults}
                    className="text-[11px] bg-gray-700 hover:bg-gray-600 px-2.5 py-1 rounded text-gray-300">
              ↺ Reset
            </button>
            <button onClick={cancelEdit}
                    className="text-[11px] bg-gray-700 hover:bg-gray-600 px-2.5 py-1 rounded text-gray-300">
              ✕ Cancel
            </button>
          </div>
        )}
      </div>

      {/* Nameplate placement controls (v0.7.0) — only in edit mode */}
      {editMode && (() => {
        const myPlate = placedNameplates.find((n) => n.person_id === activePerson);
        const equipped = household?.pets?.find((p) => p.person_id === activePerson)?.equipped?.nameplate;
        if (!myPlate && !equipped) return null;
        return (
          <div className="flex items-center gap-2 text-[11px]">
            {myPlate ? (
              <button onClick={handleRemoveMyNameplate}
                      className="bg-rose-900/40 hover:bg-rose-800/60 border border-rose-700 text-rose-200 px-2.5 py-1 rounded">
                🗑️ Remove my nameplate
              </button>
            ) : (
              <button onClick={handlePlaceMyNameplate}
                      className="bg-orange-500 hover:bg-orange-400 text-white px-2.5 py-1 rounded">
                📍 Place my nameplate
              </button>
            )}
            {myPlate && <span className="text-gray-500">drag to move</span>}
          </div>
        );
      })()}

      {/* House scene */}
      <div className="bg-gray-800 rounded-lg p-2 sm:p-4">
        <div
          ref={sceneRef}
          className={`relative aspect-[4/3] rounded-md overflow-hidden bg-gray-900 ${editMode ? 'ring-2 ring-amber-400/40' : ''}`}
          style={{
            backgroundImage: `url(${
              // v0.7.0: an equipped 'background' cosmetic for the viewed person
              // overrides the seasonal cabin. Otherwise fall back to the house bg.
              (myPet?.equipped?.background?.id && COSMETIC_IMG[myPet.equipped.background.id])
                || getHouseBackground(
                  isDay,
                  isRaining,
                  (household?.shared?.cleanliness ?? 100) < 30,
                )
            })`,
            backgroundSize: 'cover',
            backgroundPosition: 'center',
          }}
        >
          {editMode && editDraft ? (
            /* ── Edit mode: draggable ghost sprites at every spot ──────── */
            <>
              {editDraft.pet.map((spot, i) => (
                <Ghost key={`pg-${i}`} spot={spot} type="pet" index={i}
                       onDragStart={(e, t, idx) => setDragging({ type: t, index: idx })} />
              ))}
              {editDraft.mess.map((spot, i) => (
                <Ghost key={`mg-${i}`} spot={spot} type="mess" index={i}
                       onDragStart={(e, t, idx) => setDragging({ type: t, index: idx })} />
              ))}
              <div className="absolute inset-x-0 bottom-2 z-30 flex justify-center pointer-events-none">
                <span className="pointer-events-auto text-[10px] sm:text-xs bg-gray-900/80 text-gray-300 px-3 py-1.5 rounded-lg">
                  Drag 🐾 pet, 🗑️ mess or 🏷️ nameplate sprites to reposition
                </span>
              </div>
            </>
          ) : household && displaySpots ? (
            /* ── Normal mode: live pets + mess piles ───────────────────── */
            <>
              {/* Mess piles — one pile per individual overdue chore */}
              {activeMessCategories
                .flatMap(([cat, count]) => Array.from({ length: count }, (_, j) => ({ cat, j })))
                .map(({ cat, j }, i) => (
                  <MessPile
                    key={`${cat}-${j}`}
                    category={cat}
                    spot={displaySpots.mess[i % displaySpots.mess.length]}
                  />
                ))
              }

              {household.framed && (
                <WallFrame painting={household.framed} isDay={isDay}
                           onOpen={e => paintingView(household.framed, e.currentTarget, `by ${nameOf(household.framed.person_id)}`)} />
              )}
              {alive && <JarOnShelf count={household.bubbles} open={jarOpen} onClick={() => setJarOpen(v => !v)} />}
              {placePapers(household.floor_paintings).map(({ painting, spot }) => (
                <LoosePaper key={painting.id} painting={painting} spot={spot} onPickUp={() => pickUp(painting)} />
              ))}

              <LivingPets
                sceneRef={sceneRef}
                pets={atHome}
                meeting={meeting}
                house={household?.house}
                rituals={household?.rituals}
                spots={displaySpots.pet}
                places={places}
                messes={messSpots}
                myId={myPet?.person_id}
                celebratingId={celebratingId}
                pettedId={pettedId}
                pettedKey={pettedKey}
                petName={petName}
                onPetClick={handlePetClick}
                onHobby={handleHobby}
              />

              {thinkers.length > 0 && <ThoughtBubble sceneRef={sceneRef} thinkers={thinkers} />}

              {/* Mood badge */}
              {myPet && (
                <div data-keep-clear className="absolute z-[24] top-2 left-2 text-xs uppercase tracking-widest bg-gray-900/70 px-2 py-0.5 rounded">
                  <span className={MOOD_TONE[myPet.mood] || 'text-gray-300'}>{myPet.mood}</span>
                </div>
              )}

            </>
          ) : (
            <div className="absolute inset-0 flex items-center justify-center text-gray-500 text-sm">Loading…</div>
          )}

          {/* Placed nameplates (v0.7.0) — visible to all; owner can drag in edit
              mode, so this layer renders in both edit and normal mode. */}
          {placedNameplates.map((np) => {
            const isMine = np.person_id === activePerson;
            const draggable = editMode && isMine;
            const img = COSMETIC_IMG[np.cosmetic_id];
            return (
              <div
                key={np.person_id}
                data-keep-clear
                className={`absolute select-none ${draggable ? 'cursor-grab active:cursor-grabbing ring-2 ring-orange-400/60 rounded' : ''}`}
                style={{
                  left: `${np.x}%`,
                  top: `${np.y}%`,
                  transform: 'translate(-50%, -50%)',
                  zIndex: 25,
                }}
                onMouseDown={draggable ? (e) => startDragNameplate(e, np) : undefined}
                onTouchStart={draggable ? (e) => {
                  const t = e.touches[0];
                  if (t) startDragNameplate({ ...e, clientX: t.clientX, clientY: t.clientY, preventDefault: () => e.preventDefault() }, np);
                } : undefined}
                title={`${np.display_name}'s nameplate`}
              >
                <div className="relative">
                  {img ? (
                    <img src={img} alt="" className="pixelated w-[clamp(48px,18vw,128px)]"
                         style={{ objectFit: 'contain' }} />
                  ) : (
                    <div className="bg-gray-700 text-gray-100 px-3 py-1 rounded text-xs">
                      {np.cosmetic_icon || '🏷️'}
                    </div>
                  )}
                  <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                    <span className="text-[9px] sm:text-[10px] font-bold text-gray-900 drop-shadow-sm px-1 truncate max-w-[80%]">
                      {np.display_name}
                    </span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {jarOpen && !editMode && household && <PetJar count={household.bubbles} nameOf={nameOf} />}

      {/* Personal stats */}
      {!editMode && myPet && (
        <div className="bg-gray-800 rounded-lg p-4 space-y-3">
          <div className="flex items-center gap-2 text-sm text-gray-300">
            <StaticPreview design={myPet.pet_design} stage={myPet.stage} size={32} />
            <span className="font-semibold">{myPet.pet_name || personsById.get(viewedPerson)?.name || 'Your pet'}</span>
            {myPet.stage && (
              <span className="text-[10px] uppercase tracking-wider bg-gray-700 text-gray-200 px-1.5 py-0.5 rounded">
                {myPet.stage}
              </span>
            )}
            <span className={`ml-auto text-xs uppercase ${MOOD_TONE[myPet.mood] || 'text-gray-400'}`}>
              {myPet.mood}
            </span>
          </div>
          <Bar value={myPet.happiness}   label="❤️ Happiness"   color="bg-pink-500" />
          <Bar value={myPet.cleanliness} label="🛁 Cleanliness" color="bg-sky-500" />
          {myPet.mind && (
            <>
              <Bar value={myPet.mind.company} label="💬 Company" color="bg-amber-500" />
              {myPet.mind.away && (
                <p className="text-sm text-gray-300">
                  🧭 Out exploring {myPet.mind.away.name} {myPet.mind.away.emoji}
                  <span className="block text-xs text-gray-500">
                    Back around {new Date(`${myPet.mind.away.until.replace(' ', 'T')}Z`)
                      .toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </span>
                </p>
              )}
              {myPet.mind.want && (
                <p className="text-sm text-gray-300">
                  🌠 Wants: {myPet.mind.want}
                  <span className="block text-xs text-gray-500">{myPet.mind.want_hint}</span>
                </p>
              )}
              <button type="button" onClick={() => setSubTab('chat')}
                      className="w-full bg-gray-700 hover:bg-gray-600 rounded-xl px-3 py-2 text-sm text-gray-200">
                💬 Chat with {petName(myPet)}
              </button>
            </>
          )}
        </div>
      )}

      {/* Shared household summary */}
      {!editMode && household && <HouseholdShared shared={household.shared} />}
    </div>
  );
}
