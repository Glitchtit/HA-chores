const KEYBOARD_PX = 150; // more than a suggestion bar, less than any keyboard
const SETTLE_MS = 300;

// Ingress runs in an iframe, and only the top page's viewport shrinks for the keyboard
function topViewport() {
  try {
    return window.top.visualViewport;
  } catch {
    return window.visualViewport; // embedded by another origin
  }
}

/* Calls `onClose` when the on-screen keyboard closes: Android's back key hides it but keeps the focus.
 * It leaves the focus alone, as taking it by mistake would close a keyboard that is just opening.
 * Some Home Assistant apps don't resize anything for the keyboard. There, dragging outside
 * the field counts as being done typing, and blurs it. Returns a function that stops watching. */
export function watchKeyboard(field, onClose, viewport = topViewport(), page = document) {
  const height = () => viewport.height * viewport.scale; // pinch zoom is not a keyboard
  const start = height();
  let lowest = start;
  let timer;
  const onResize = () => {
    lowest = Math.min(lowest, height());
    clearTimeout(timer);
    // Some apps shrink the page twice while the keyboard opens, so it dips and grows back
    timer = setTimeout(() => {
      if (height() - lowest > KEYBOARD_PX && height() > start - KEYBOARD_PX) onClose();
    }, SETTLE_MS);
  };
  const onDrag = (e) => {
    if (e.target !== field && start - lowest < KEYBOARD_PX) field.blur();
  };
  viewport.addEventListener('resize', onResize);
  page.addEventListener('touchmove', onDrag, { passive: true });
  return () => {
    clearTimeout(timer);
    viewport.removeEventListener('resize', onResize);
    page.removeEventListener('touchmove', onDrag);
  };
}
