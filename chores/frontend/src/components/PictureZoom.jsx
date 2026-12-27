/* One picture, large over the page. Tap anywhere or press Escape to close.
 * `opener` is the element that gets the keyboard focus back. */
export default function PictureZoom({ src, alt, caption, opener, onClose }) {
  const close = () => {
    opener?.focus();
    onClose();
  };
  return (
    // !mt-0: the page's space-y would push it down
    <div role="dialog" aria-modal="true" aria-label={alt}
         className="fixed inset-0 !mt-0 z-50 bg-black/60 backdrop-blur-sm">
      {/* The only control, so Tab stays on it */}
      <button type="button" autoFocus aria-label="Close picture" onClick={close}
              onKeyDown={e => {
                if (e.key === 'Escape') close();
                if (e.key === 'Tab') e.preventDefault();
              }}
              className="h-full w-full flex flex-col items-center justify-center gap-3 p-4 cursor-zoom-out">
        <img src={src} alt={alt} className="min-h-0 max-h-full max-w-full object-contain rounded-lg" />
        {caption && <span className="text-sm text-gray-200">{caption}</span>}
        <span aria-hidden className="absolute top-4 right-4 h-10 w-10 flex items-center justify-center rounded-full bg-gray-900 text-gray-200">✕</span>
      </button>
    </div>
  );
}
