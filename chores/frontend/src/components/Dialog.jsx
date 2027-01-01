import { createContext, useCallback, useContext, useLayoutEffect, useRef, useState } from 'react';

/* A dialog over the page: a sheet from the bottom on a phone, centred on a wider screen.
 * The native element keeps the keyboard focus inside and closes on Escape. */
export default function Dialog({ title, onClose, children, wide = false }) {
  const ref = useRef(null);
  // Layout effect: closed while still on the page, or the focus does not go back
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el.open) el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={e => { e.preventDefault(); onClose(); }}
            onMouseDown={e => { if (e.target === ref.current) onClose(); }}
            className={`sheet-dialog ${wide ? 'sm:max-w-xl' : 'sm:max-w-md'}`}>
      <div className="p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] sm:pb-5">
        <div className="flex items-start justify-between gap-3 mb-4">
          <h2 className="text-2xl font-extrabold leading-tight">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close"
                  className="btn-plain -mr-2 -mt-2 w-11 text-xl text-gray-400">✕</button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

const ConfirmContext = createContext(null);

/** `await confirm({ title, text, action })` resolves to true or false. */
export const useConfirm = () => useContext(ConfirmContext);

export function ConfirmProvider({ children }) {
  const [asked, setAsked] = useState(null);
  const confirm = useCallback((question) => new Promise(resolve => setAsked({ ...question, resolve })), []);
  const answer = (yes) => { asked.resolve(yes); setAsked(null); };
  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      {asked && (
        <Dialog title={asked.title} onClose={() => answer(false)}>
          {asked.text && <p className="text-gray-300 -mt-1 mb-5">{asked.text}</p>}
          <div className="grid grid-cols-2 gap-3">
            <button type="button" className="btn-quiet" onClick={() => answer(false)}>Cancel</button>
            <button type="button" className={asked.danger ? 'btn-danger' : 'btn-main'} onClick={() => answer(true)}>
              {asked.action}
            </button>
          </div>
        </Dialog>
      )}
    </ConfirmContext.Provider>
  );
}
