// Free floor between the rug, the bed and the bowl; [left %, top %, turn in degrees]
export const PAPER_SPOTS = [
  [40, 68, -14], [63, 73, 18], [50, 82, 6], [73, 65, -24], [41, 92, 22], [65, 88, -8], [54, 62, 30], [31, 71, 10],
];

/* A spot for each loose painting: its own by id, or the next free one, so that
 * papers never hide each other and mostly stay put when others are picked up. */
export function placePapers(paintings) {
  const taken = new Set();
  return [...paintings].sort((a, b) => a.id - b.id).slice(0, PAPER_SPOTS.length).map(painting => {
    let spot = painting.id % PAPER_SPOTS.length;
    while (taken.has(spot)) spot = (spot + 1) % PAPER_SPOTS.length;
    taken.add(spot);
    return { painting, spot: PAPER_SPOTS[spot] };
  });
}
