import { useCallback, useEffect, useMemo, useState } from 'react';
import * as api from '../api';
import Art from './Art';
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
import hatTeacup      from '../assets/pets/cosmetics/hats/hat_teacup.png';
import hatBasket      from '../assets/pets/cosmetics/hats/hat_basket.png';
import hatLid         from '../assets/pets/cosmetics/hats/hat_lid.png';
import hatSaucepan    from '../assets/pets/cosmetics/hats/hat_saucepan.png';
import hatHardhat     from '../assets/pets/cosmetics/hats/hat_hardhat.png';
import particleSparkle   from '../assets/pets/cosmetics/particles/particle_sparkle.webp';
import particleHearts    from '../assets/pets/cosmetics/particles/particle_hearts.webp';
import particleFire      from '../assets/pets/cosmetics/particles/particle_fire.webp';
import particleSnow      from '../assets/pets/cosmetics/particles/particle_snow.webp';
import particleLeaves    from '../assets/pets/cosmetics/particles/particle_leaves.webp';
import particleBlossoms  from '../assets/pets/cosmetics/particles/particle_blossoms.webp';
import particleLightning from '../assets/pets/cosmetics/particles/particle_lightning.webp';
import particleMusic     from '../assets/pets/cosmetics/particles/particle_music.webp';
import particleBubbles   from '../assets/pets/cosmetics/particles/particle_bubbles.webp';
import particlePaws      from '../assets/pets/cosmetics/particles/particle_paws.webp';
import particleRainbow   from '../assets/pets/cosmetics/particles/particle_rainbow.webp';
import particleStars     from '../assets/pets/cosmetics/particles/particle_stars.webp';
import bgMeadow          from '../assets/pets/cosmetics/backgrounds/bg_meadow.png';
import bgBeach           from '../assets/pets/cosmetics/backgrounds/bg_beach.png';
import bgSpace           from '../assets/pets/cosmetics/backgrounds/bg_space.png';
import bgForest          from '../assets/pets/cosmetics/backgrounds/bg_forest.png';
import bgAurora          from '../assets/pets/cosmetics/backgrounds/bg_aurora.png';
import plateGold         from '../assets/pets/cosmetics/nameplates/plate_gold.png';
import plateSilver       from '../assets/pets/cosmetics/nameplates/plate_silver.png';

const COSMETIC_IMG = {
  hat_party:          hatParty,
  hat_crown:          hatCrown,
  hat_chef:           hatChef,
  hat_top:            hatTop,
  hat_wizard:         hatWizard,
  hat_beanie:         hatBeanie,
  hat_cowboy:         hatCowboy,
  hat_pirate:         hatPirate,
  hat_viking:         hatViking,
  hat_propeller:      hatPropeller,
  hat_cat_ears:       hatCatEars,
  hat_fox_ears:       hatFoxEars,
  hat_bunny_ears:     hatBunnyEars,
  hat_flower_crown:   hatFlowerCrown,
  hat_santa:          hatSanta,
  hat_sun:            hatSun,
  hat_beret:          hatBeret,
  hat_graduate:       hatGraduate,
  hat_halo:           hatHalo,
  hat_laurel:         hatLaurel,
  hat_teacup:         hatTeacup,
  hat_basket:         hatBasket,
  hat_lid:            hatLid,
  hat_saucepan:       hatSaucepan,
  hat_hardhat:        hatHardhat,
  particle_sparkle:   particleSparkle,
  particle_hearts:    particleHearts,
  particle_fire:      particleFire,
  particle_snow:      particleSnow,
  particle_leaves:    particleLeaves,
  particle_blossoms:  particleBlossoms,
  particle_lightning: particleLightning,
  particle_music:     particleMusic,
  particle_bubbles:   particleBubbles,
  particle_paws:      particlePaws,
  particle_rainbow:   particleRainbow,
  particle_stars:     particleStars,
  bg_meadow:          bgMeadow,
  bg_beach:           bgBeach,
  bg_space:           bgSpace,
  bg_forest:          bgForest,
  bg_aurora:          bgAurora,
  plate_gold:         plateGold,
  plate_silver:       plateSilver,
};

const SLOT_LABEL = {
  hat: 'Hats',
  background: 'Backgrounds',
  particle: 'Particles',
  nameplate: 'Nameplates',
  evolution: 'Evolution',
};

const SLOT_ORDER = ['hat', 'background', 'particle', 'nameplate'];

function ItemCard({ item, onPurchase, onEquip, onUnequip, tokens, busy }) {
  const cantAfford = !item.owned && item.unlock_type === 'shop' && item.cost_tokens > tokens;
  const lockedByLevel = !item.owned && item.unlock_type === 'level' && !item.unlocked;
  const bossLocked = !item.owned && item.unlock_type === 'boss';

  const button = (label, onClick, { look = 'btn-main', off = false } = {}) => (
    <button type="button" className={`${look} mt-2 w-full px-2`} onClick={onClick} disabled={busy || off}>{label}</button>
  );
  let cta;
  if (item.equipped) cta = button('Take off', () => onUnequip(item.slot), { look: 'btn-quiet' });
  else if (item.owned) cta = button('Wear', () => onEquip(item.id));
  else if (bossLocked) cta = <p className="mt-2 flex min-h-[44px] items-center text-sm text-gray-400">Beat its boss to get it</p>;
  else if (lockedByLevel) cta = <p className="mt-2 flex min-h-[44px] items-center text-sm text-gray-400">From level {item.unlock_value}</p>;
  else if (item.cost_tokens > 0) {
    cta = button(<><Art name="coin" size={22} />{item.cost_tokens}</>, () => onPurchase(item.id), { off: cantAfford });
  } else cta = button('Take it', () => onPurchase(item.id));

  const src = COSMETIC_IMG[item.id];
  return (
    <div className={`flex flex-col items-center rounded-2xl p-3 text-center ${item.equipped ? 'bg-gray-700 ring-2 ring-candle' : 'bg-gray-800'}`}>
      {src
        ? <img src={src} alt="" className={`pixelated h-20 w-20 object-contain ${bossLocked || lockedByLevel ? 'opacity-40 grayscale' : ''}`} />
        : <Art icon={item.icon || '✨'} size={80} />}
      <span className="mt-1.5 flex-1 font-semibold leading-tight">{item.name}</span>
      {cta}
    </div>
  );
}

export default function PetShop({ personId, viewMode = 'shop', onChange }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const reload = useCallback(async () => {
    if (!personId) return;
    try {
      const d = await api.getMyCosmetics(personId);
      setData(d);
    } catch (e) {
      setError('Could not open the shop');
    }
  }, [personId]);

  useEffect(() => {
    reload();
  }, [reload]);

  const handlePurchase = async (cosmeticId) => {
    setBusy(true);
    setError(null);
    try {
      await api.purchaseCosmetic(personId, cosmeticId);
      await reload();
      onChange?.();
    } catch (e) {
      setError(e?.response?.data?.detail || 'Could not buy it');
    } finally {
      setBusy(false);
    }
  };

  const handleEquip = async (cosmeticId) => {
    setBusy(true);
    setError(null);
    try {
      await api.equipCosmetic(personId, cosmeticId);
      await reload();
      onChange?.();
    } catch (e) {
      setError(e?.response?.data?.detail || 'Could not put it on');
    } finally {
      setBusy(false);
    }
  };

  const handleUnequip = async (slot) => {
    setBusy(true);
    setError(null);
    try {
      await api.unequipCosmetic(personId, slot);
      await reload();
      onChange?.();
    } catch (e) {
      setError(e?.response?.data?.detail || 'Could not take it off');
    } finally {
      setBusy(false);
    }
  };

  const filtered = useMemo(() => {
    if (!data?.items) return [];
    return viewMode === 'wardrobe' ? data.items.filter((i) => i.owned) : data.items;
  }, [data, viewMode]);

  const grouped = useMemo(() => {
    const groups = {};
    for (const slot of SLOT_ORDER) groups[slot] = [];
    for (const item of filtered) {
      if (!groups[item.slot]) groups[item.slot] = [];
      groups[item.slot].push(item);
    }
    return groups;
  }, [filtered]);

  if (!data) return <p className="text-gray-400">{error || 'Loading…'}</p>;

  return (
    <div className="space-y-7">
      <p className="flex items-center gap-2 text-lg font-bold"><Art name="coin" size={32} />{data.tokens} coins</p>
      {error && <p role="alert" className="font-semibold text-late">{error}</p>}
      {viewMode === 'wardrobe' && filtered.length === 0 && (
        <p className="text-gray-300">Nothing in here yet. Coins from chores buy the first hat.</p>
      )}
      {SLOT_ORDER.map((slot) => grouped[slot]?.length > 0 && (
        <section key={slot}>
          <h2 className="text-xl font-bold">{SLOT_LABEL[slot] || slot}</h2>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {grouped[slot].map((item) => (
              <ItemCard key={item.id} item={item} tokens={data.tokens} busy={busy}
                        onPurchase={handlePurchase} onEquip={handleEquip} onUnequip={handleUnequip} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
