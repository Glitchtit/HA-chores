/* One colour per person, by their place in the household list. */
const COLORS = ['#ff8b3d', '#8fd6fb', '#f99ab8', '#9fd68a', '#c9a8ff', '#ffd27a'];

export const colorOf = (persons, id) => {
  const i = persons.findIndex(p => p.entity_id === id);
  return i < 0 ? '#b58c80' : COLORS[i % COLORS.length];
};
export const nameOf = (persons, id) => persons.find(p => p.entity_id === id)?.name || 'Someone';
export const firstName = (name) => (name || '').split(' ')[0];
