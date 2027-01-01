import { useCallback, useEffect, useMemo, useState } from 'react';
import * as api from '../api';
import { COSMETIC_IMG } from '../utils/cosmetics';
import Art from './Art';

const SLOT_LABEL = {
  hat: 'Hats',
  background: 'Rooms',
  particle: 'Effects',
  nameplate: 'Plates',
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
  const [use, stop] = item.slot === 'hat' ? ['Wear', 'Take off'] : ['Use', 'Stop using'];
  let cta;
  if (item.equipped) cta = button(stop, () => onUnequip(item.slot), { look: 'btn-quiet' });
  else if (item.owned) cta = button(use, () => onEquip(item.id));
  else if (bossLocked) cta = <p className="mt-2 flex min-h-[44px] items-center text-sm text-gray-400">Beat its boss to get it</p>;
  else if (lockedByLevel) cta = <p className="mt-2 flex min-h-[44px] items-center text-sm text-gray-400">From level {item.unlock_value}</p>;
  else if (item.cost_tokens > 0) {
    cta = button(<><Art name="coin" size={22} />{item.cost_tokens}</>, () => onPurchase(item.id), { off: cantAfford });
  } else cta = button('Take it', () => onPurchase(item.id));

  const src = COSMETIC_IMG[item.id];
  return (
    <div className={`flex flex-col items-center rounded-2xl p-3 text-center ${item.equipped ? 'bg-gray-700 ring-2 ring-candle' : 'bg-gray-800'}`}>
      {src
        ? <img src={src} alt="" className={`${item.slot === 'background' ? 'aspect-[4/3] w-full rounded-lg object-cover' : 'pixelated h-20 w-20 object-contain'} ${bossLocked || lockedByLevel ? 'opacity-40 grayscale' : ''}`} />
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
  const [picked, setPicked] = useState('hat');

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
      setError(e?.response?.data?.detail || 'Could not change it');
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
      setError(e?.response?.data?.detail || 'Could not change it');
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

  const slots = SLOT_ORDER.filter((s) => grouped[s]?.length > 0);
  const slot = slots.includes(picked) ? picked : slots[0];

  if (!data) return <p className="text-gray-400">{error || 'Loading…'}</p>;

  return (
    <div className="space-y-7">
      <p className="flex items-center gap-2 text-lg font-bold"><Art name="coin" size={32} />{data.tokens} coins</p>
      {error && <p role="alert" className="font-semibold text-late">{error}</p>}
      {viewMode === 'wardrobe' && filtered.length === 0 && (
        <p className="text-gray-300">Nothing in here yet. Coins from chores buy the first hat.</p>
      )}
      {slot && (
        <>
          <div className="seg text-[15px]">
            {slots.map((s) => (
              <button key={s} type="button" aria-pressed={s === slot} onClick={() => setPicked(s)}>{SLOT_LABEL[s]}</button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {grouped[slot].map((item) => (
              <ItemCard key={item.id} item={item} tokens={data.tokens} busy={busy}
                        onPurchase={handlePurchase} onEquip={handleEquip} onUnequip={handleUnequip} />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
