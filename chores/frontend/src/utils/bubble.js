const GAP = 3;
const STEP = 3;

function overlap(a, b) {
  const w = Math.min(a.left + a.width, b.left + b.width + GAP) - Math.max(a.left, b.left - GAP);
  const h = Math.min(a.top + a.height, b.top + b.height + GAP) - Math.max(a.top, b.top - GAP);
  return w > 0 && h > 0 ? w * h : 0;
}

/* Where a pet's bubble goes: the free spot closest to its head, centred on it
 * when possible. When nothing is free it takes the spot that hides the least.
 * `hidden` is how many square pixels it covers there, 0 when the spot is free.
 * All values are pixels inside the scene; `head` is the top centre of the pet. */
export function placeBubble({ width, height }, scene, head, obstacles) {
  let best = { left: 0, top: 0, hidden: Infinity };
  let bestScore = Infinity;
  for (let top = GAP; top <= scene.height - height - GAP; top += STEP) {
    for (let left = GAP; left <= scene.width - width - GAP; left += STEP) {
      const box = { left, top, width, height };
      const dx = Math.max(left - head.x, 0, head.x - left - width);
      const dy = Math.max(top - head.y, 0, head.y - top - height);
      const hidden = obstacles.reduce((sum, o) => sum + overlap(box, o), 0);
      const score = hidden * 1000 + Math.hypot(dx, dy) + Math.abs(left + width / 2 - head.x) / 10;
      if (score < bestScore) {
        bestScore = score;
        best = { left, top, hidden };
      }
    }
  }
  return best;
}
