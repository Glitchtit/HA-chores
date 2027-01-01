import { colorOf } from '../utils/people';

/* A person: their picture from Home Assistant, or their first letter in their colour. */
export default function Face({ person, persons, size = 44 }) {
  const style = { width: size, height: size, fontSize: size * 0.48, background: colorOf(persons, person.entity_id) };
  return person.avatar_url
    ? <img src={person.avatar_url} alt="" style={style} className="shrink-0 rounded-xl object-cover" />
    : (
      <span aria-hidden style={style}
            className="shrink-0 inline-flex items-center justify-center rounded-xl font-extrabold text-ember-ink">
        {person.name.charAt(0).toUpperCase()}
      </span>
    );
}
