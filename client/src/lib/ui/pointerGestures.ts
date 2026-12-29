import { followPointer } from "./followPointer";
import { LONG_PRESS_MS, MOUSE_SLOP, TOUCH_SLOP } from "./press";

export interface Press {
  pointerId: number | null;
  clientX: number;
  clientY: number;
  pointerType: string;
}

export interface DragSteps {
  start: (at: Press) => void;
  move: (event: PointerEvent) => void;
  end: (dropped: boolean) => void;
  tap?: () => void;
  pan?: (dx: number) => void;
}

interface DragOptions {
  slop?: number;
  axis?: "x" | "y";
  taken?: boolean;
}

const RELEASED = "pointerup";
const HELD_BACK = ["touchmove", "contextmenu"];
const FOLLOW_UPS = ["click", "contextmenu"];

const belongs = (press: Press, event: Event) =>
  !(event instanceof PointerEvent) || press.pointerId === null || event.pointerId === press.pointerId;

const travel = (press: Press, event: PointerEvent) => [
  Math.abs(event.clientX - press.clientX),
  Math.abs(event.clientY - press.clientY),
];

const strayed = (press: Press, event: PointerEvent) => travel(press, event).some((distance) => distance > TOUCH_SLOP);

const refuse = (event: Event) => event.preventDefault();

const swallow = (event: Event) => {
  event.preventDefault();
  event.stopPropagation();
};

const dropClick = () => window.removeEventListener("click", swallow, true);

export const swallowClick = () => {
  window.addEventListener("click", swallow, { capture: true, once: true });
  window.addEventListener("pointerdown", dropClick, { capture: true, once: true });
};

export const afterPress = (work: () => void) => {
  const unfollow = followPointer(
    () => {},
    () => {
      unfollow();
      requestAnimationFrame(work);
    },
    true,
  );
};

export const swallowPress = (press: PointerEvent) => {
  swallow(press);
  FOLLOW_UPS.forEach((type) => window.addEventListener(type, swallow, true));
  afterPress(() => FOLLOW_UPS.forEach((type) => window.removeEventListener(type, swallow, true)));
};

export const holdPress = (press: Press, held: () => void, slipped?: () => void): (() => void) => {
  const timer = setTimeout(held, LONG_PRESS_MS);
  const stop = () => {
    clearTimeout(timer);
    unfollow();
  };
  const slip = () => {
    stop();
    slipped?.();
  };
  const unfollow = followPointer(
    (event) => {
      if (belongs(press, event) && strayed(press, event)) slip();
    },
    (event) => {
      if (!belongs(press, event)) return;
      if (event.type === RELEASED) stop();
      else slip();
    },
    true,
  );
  return stop;
};

export const trackDrag = (
  press: Press,
  steps: DragSteps,
  { slop = MOUSE_SLOP, axis, taken = false }: DragOptions = {},
): (() => void) => {
  const touch = press.pointerType === "touch";
  let phase: "waiting" | "panning" | "dragging" = "waiting";
  let lastX = press.clientX;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const start = (at: Press) => {
    phase = "dragging";
    if (touch) HELD_BACK.forEach((type) => window.addEventListener(type, refuse, { passive: false }));
    steps.start(at);
  };

  const stop = () => {
    clearTimeout(timer);
    unfollow();
    HELD_BACK.forEach((type) => window.removeEventListener(type, refuse));
  };

  const wander = (event: PointerEvent, dx: number, dy: number) => {
    if (phase === "waiting" && strayed(press, event)) {
      clearTimeout(timer);
      if (!steps.pan || dx < dy) {
        stop();
        return;
      }
      phase = "panning";
    }
    if (phase === "panning") steps.pan?.(event.clientX - lastX);
    lastX = event.clientX;
  };

  const onMove = (event: PointerEvent) => {
    if (!belongs(press, event)) return;
    if (phase === "dragging") {
      steps.move(event);
      return;
    }
    const [dx, dy] = travel(press, event);
    if (touch) {
      wander(event, dx, dy);
      return;
    }
    const along = axis === "x" ? dx : axis === "y" ? dy : Math.max(dx, dy);
    if (along <= slop || (axis === "x" && dx < dy)) return;
    start(event);
    steps.move(event);
  };

  const onEnd = (event: Event) => {
    if (!belongs(press, event)) return;
    stop();
    const released = event.type === RELEASED;
    if (phase === "dragging") {
      swallowClick();
      steps.end(released);
    } else if (phase === "waiting" && released) steps.tap?.();
  };

  const unfollow = followPointer(onMove, onEnd, true);
  if (taken) start(press);
  else if (touch) timer = setTimeout(() => start(press), LONG_PRESS_MS);
  return stop;
};
