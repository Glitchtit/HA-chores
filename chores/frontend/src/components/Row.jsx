import Art from './Art';

/* One line in a list: sprite, name, a note, and what you can do about it.
 * With `onToggle` the line opens to show its children. */
export default function Row({ icon, title, note, late, action, open, onToggle, leaving, faded, children }) {
  const head = (
    <>
      <Art icon={icon} className={faded ? 'opacity-50' : ''} />
      <span className="min-w-0 flex-1 text-left">
        <span className={`block text-[17px] font-semibold leading-snug break-words ${faded ? 'text-gray-400' : ''}`}>{title}</span>
        {note && <span className={`block text-sm ${late ? 'text-late' : 'text-gray-400'}`}>{note}</span>}
      </span>
    </>
  );
  const box = 'flex min-w-0 flex-1 items-center gap-3 rounded-lg';
  return (
    <li className={`border-b border-gray-700 ${leaving ? 'row-done' : ''}`}>
      <div className="flex min-h-[70px] items-center gap-3 py-2">
        {onToggle
          ? <button type="button" aria-expanded={!!open} onClick={onToggle} className={box}>{head}</button>
          : <div className={box}>{head}</div>}
        {action}
      </div>
      {open && children}
    </li>
  );
}
