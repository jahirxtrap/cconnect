const PINCH_DELTA = 100;
const HALF = 2;
const FINGERS = 2;

/** Hands a two-finger pinch over as the Ctrl wheel a trackpad sends. */
export function pinchWheel(node: HTMLElement, enabled = true) {
  if (!enabled) return;
  let spread = 0;

  const onMove = (event: TouchEvent) => {
    if (event.touches.length !== FINGERS) {
      spread = 0;
      return;
    }
    if (event.cancelable) event.preventDefault();
    const [first, second] = event.touches;
    const next = Math.hypot(first.clientX - second.clientX, first.clientY - second.clientY);
    if (spread > 0 && next !== spread) {
      event.target?.dispatchEvent(
        new WheelEvent("wheel", {
          bubbles: true,
          cancelable: true,
          ctrlKey: true,
          clientX: (first.clientX + second.clientX) / HALF,
          clientY: (first.clientY + second.clientY) / HALF,
          deltaY: -Math.log(next / spread) * PINCH_DELTA,
        }),
      );
    }
    spread = next;
  };

  const onEnd = () => (spread = 0);

  node.addEventListener("touchmove", onMove, { passive: false });
  node.addEventListener("touchend", onEnd);
  node.addEventListener("touchcancel", onEnd);
  return {
    destroy() {
      node.removeEventListener("touchmove", onMove);
      node.removeEventListener("touchend", onEnd);
      node.removeEventListener("touchcancel", onEnd);
    },
  };
}
