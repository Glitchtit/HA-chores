import Dialog from './Dialog';
import Face from './Face';

/* Pick somebody. `onHousehold` adds the shared view to the list. */
export default function PersonPickerModal({ title, persons, current, onSelect, onHousehold, onCancel }) {
  return (
    <Dialog title={title} onClose={onCancel}>
      <ul className="-my-2">
        {persons.map(p => (
          <li key={p.entity_id} className="border-b border-gray-700 last:border-0">
            <button type="button" onClick={() => onSelect(p.entity_id)} aria-current={p.entity_id === current || undefined}
                    className="flex w-full items-center gap-3 rounded-lg py-3 text-left">
              <Face person={p} persons={persons} />
              <span className="flex-1">
                <span className="block text-[17px] font-semibold">{p.name}</span>
                <span className="block text-sm text-gray-400">Level {p.level || 1}</span>
              </span>
              {p.entity_id === current && <span className="text-sm font-bold text-candle">Now</span>}
            </button>
          </li>
        ))}
      </ul>
      {onHousehold && (
        <button type="button" className="btn-quiet mt-4 w-full" onClick={onHousehold}>Show the whole household</button>
      )}
    </Dialog>
  );
}
