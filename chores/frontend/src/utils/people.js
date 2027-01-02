/* One colour per person: that of their pet. People with the same pet get their own shade of it. */
const SHADES = {
  orange_black: ['#ff8b3d', '#ffc79a', '#d9691e'],
  blue_black: ['#8fd6fb', '#4fa8e8', '#cdeeff'],
};
const designOf = (p) => (SHADES[p.pet_design] ? p.pet_design : 'orange_black');

export const colorOf = (persons, id) => {
  const person = persons.find(p => p.entity_id === id);
  if (!person) return '#b58c80';
  const design = designOf(person);
  // By id, not by place in the list: the list is sorted by XP, and a shade must not move when someone is overtaken.
  const same = persons.filter(p => designOf(p) === design).map(p => p.entity_id).sort();
  return SHADES[design][same.indexOf(id) % SHADES[design].length];
};
export const nameOf = (persons, id) => persons.find(p => p.entity_id === id)?.name || 'Someone';
export const firstName = (name) => (name || '').split(' ')[0];
