const GESTURE_MS = 1000;
const SCROLL_KEYS = new Set(["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " ", "Tab"]);
const FIND_KEYS = new Set(["f", "g"]);
const GESTURES = ["wheel", "touchstart", "touchmove", "touchend"] as const;
const RELEASES = ["pointerup", "pointercancel"] as const;

let pressed = false;
let finding = false;
let last = Number.NEGATIVE_INFINITY;

export const personScrolls = () => {
  last = performance.now();
};

export const personScrolling = () => pressed || finding || performance.now() - last < GESTURE_MS;

const opensFind = (event: KeyboardEvent) =>
  !event.defaultPrevented && (event.key === "F3" || ((event.ctrlKey || event.metaKey) && FIND_KEYS.has(event.key.toLowerCase())));

export const watchPerson = (node: HTMLElement) => {
  const press = () => (pressed = true);
  const release = () => {
    if (pressed) personScrolls();
    pressed = false;
  };
  const move = (event: PointerEvent) => {
    if (!event.buttons) release();
  };
  const key = (event: KeyboardEvent) => {
    const target = event.target as Node;
    if (opensFind(event)) finding = true;
    else if (SCROLL_KEYS.has(event.key) && (target === document.body || node.contains(target))) personScrolls();
  };
  const back = () => (finding = false);
  const passive = { passive: true };
  for (const gesture of GESTURES) node.addEventListener(gesture, personScrolls, passive);
  node.addEventListener("pointerdown", press, passive);
  for (const done of RELEASES) window.addEventListener(done, release, passive);
  window.addEventListener("pointermove", move, passive);
  window.addEventListener("keydown", key);
  window.addEventListener("focus", back);
  return () => {
    for (const gesture of GESTURES) node.removeEventListener(gesture, personScrolls);
    node.removeEventListener("pointerdown", press);
    for (const done of RELEASES) window.removeEventListener(done, release);
    window.removeEventListener("pointermove", move);
    window.removeEventListener("keydown", key);
    window.removeEventListener("focus", back);
  };
};
