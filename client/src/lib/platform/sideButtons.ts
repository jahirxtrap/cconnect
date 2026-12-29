import { isTauri } from "./index";

export type SideStep = "back" | "forward";

const STEPS: Partial<Record<number, SideStep>> = { 3: "back", 4: "forward" };

const POINTER_EVENTS = ["pointerdown", "pointerup"] as const;
const MOUSE_EVENTS = ["mousedown", "mouseup", "auxclick"] as const;

export const followSideButtons = (take: (step: SideStep) => void) => {
  const onPointer = (event: PointerEvent) => {
    if (STEPS[event.button]) event.stopImmediatePropagation();
  };
  const onMouse = (event: MouseEvent) => {
    const step = STEPS[event.button];
    if (!step) return;
    event.stopImmediatePropagation();
    if (!isTauri) return;
    event.preventDefault();
    if (event.type === "mouseup") take(step);
  };
  POINTER_EVENTS.forEach((name) => window.addEventListener(name, onPointer, true));
  MOUSE_EVENTS.forEach((name) => window.addEventListener(name, onMouse, true));
  return () => {
    POINTER_EVENTS.forEach((name) => window.removeEventListener(name, onPointer, true));
    MOUSE_EVENTS.forEach((name) => window.removeEventListener(name, onMouse, true));
  };
};
