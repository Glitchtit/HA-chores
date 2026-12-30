const KEYBOARD_PX = 150; // more than a suggestion bar, less than any keyboard

// Ingress runs in an iframe, and only the top page's viewport shrinks for the keyboard
function topViewport() {
  try {
    return window.top.visualViewport;
  } catch {
    return window.visualViewport; // embedded by another origin
  }
}

/* Blurs `field` when the on-screen keyboard closes: Android's back key hides it but keeps the focus.
 * Some Home Assistant apps don't resize anything for the keyboard. There, dragging outside
 * the field counts as being done typing. Returns a function that stops watching. */
export function blurWithKeyboard(field, viewport = topViewport(), page = document) {
  const height = () => viewport.height * viewport.scale; // pinch zoom is not a keyboard
  const start = height();
  let lowest = start;
  const onResize = () => {
    lowest = Math.min(lowest, height());
    if (height() - lowest > KEYBOARD_PX) field.blur();
  };
  const onDrag = (e) => {
    if (e.target !== field && start - lowest < KEYBOARD_PX) field.blur();
  };
  viewport.addEventListener('resize', onResize);
  page.addEventListener('touchmove', onDrag, { passive: true });
  return () => {
    viewport.removeEventListener('resize', onResize);
    page.removeEventListener('touchmove', onDrag);
  };
}
