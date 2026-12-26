/* Which power-up a tile shows, mirroring the backend pick in apply_powerup_to_xp:
 * streak shields never apply to a tile, an 'any' power-up applies everywhere but a
 * specific one wins over it, and among equals the higher multiplier goes first.
 * Pure — the input array is left as it was. Returns the power-up, or null when
 * none of them applies. */
export function pickPowerup(powerups, difficulty) {
  if (!powerups) return null;
  const candidates = powerups.filter(
    p => p.powerup_type !== 'streak_shield' && (p.applies_to === 'any' || p.applies_to === difficulty)
  );
  const ranked = candidates.slice().sort((a, b) => {
    const aSpecific = a.applies_to === difficulty ? 0 : 1;
    const bSpecific = b.applies_to === difficulty ? 0 : 1;
    if (aSpecific !== bSpecific) return aSpecific - bSpecific;
    return (b.multiplier ?? 1) - (a.multiplier ?? 1);
  });
  return ranked[0] || null;
}
