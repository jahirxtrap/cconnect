const HALF = 2;
const MOUSE = "mouse";

export interface TouchZoom {
  begin: (x: number, y: number) => void;
  move: (ratio: number, dx: number, dy: number) => void;
  end: () => void;
  toggle?: (x: number, y: number) => void;
}

export type Span = [from: number, to: number];

export const heldIn = (shift: number, focus: number, factor: number, content: Span, view: Span, rest = 0): number => {
  const [start, end] = content.map((edge) => focus + (edge - focus) * factor);
  const [from, to] = view;
  const spare = to - from - (end - start);
  return spare >= 0 ? from - start + spare * rest : Math.min(from - start, Math.max(to - end, shift));
};

type Placed = Pick<DOMRect, "left" | "width">;

export const besideHeld = (page: Placed, held: Placed, factor: number, room: number): number => {
  const margin = ({ width }: Placed) => Math.max(0, (room - width * factor) / HALF);
  return margin(page) - margin(held) - (page.left - held.left) * factor;
};

interface Grip {
  spread: number;
  x: number;
  y: number;
}

export const touchZoom = (node: HTMLElement, { begin, move, end, toggle }: TouchZoom): (() => void) => {
  const points = new Map<number, { x: number; y: number }>();
  let pointer = MOUSE;
  let grip: Grip | null = null;

  const shape = (): Grip => {
    const [first, second] = [...points.values()];
    return {
      spread: Math.hypot(first.x - second.x, first.y - second.y),
      x: (first.x + second.x) / HALF,
      y: (first.y + second.y) / HALF,
    };
  };

  const down = (event: PointerEvent) => {
    pointer = event.pointerType;
    if (event.isPrimary) points.clear();
    points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (grip || points.size !== 2) return;
    const landed = shape();
    if (landed.spread <= 0) return;
    grip = landed;
    begin(landed.x, landed.y);
  };

  const moved = (event: PointerEvent) => {
    if (!points.has(event.pointerId)) return;
    points.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (!grip || points.size < 2) return;
    const now = shape();
    move(now.spread / grip.spread, now.x - grip.x, now.y - grip.y);
  };

  const up = (event: PointerEvent) => {
    points.delete(event.pointerId);
    if (!grip || points.size >= 2) return;
    grip = null;
    end();
  };

  const hold = (event: TouchEvent) => {
    if (event.touches.length > 1 && event.cancelable) event.preventDefault();
  };

  const twice = (event: MouseEvent) => {
    if (pointer !== MOUSE) toggle?.(event.clientX, event.clientY);
  };

  node.addEventListener("pointerdown", down);
  node.addEventListener("pointermove", moved);
  node.addEventListener("pointerup", up);
  node.addEventListener("pointercancel", up);
  node.addEventListener("touchmove", hold, { passive: false });
  node.addEventListener("dblclick", twice);
  return () => {
    node.removeEventListener("pointerdown", down);
    node.removeEventListener("pointermove", moved);
    node.removeEventListener("pointerup", up);
    node.removeEventListener("pointercancel", up);
    node.removeEventListener("touchmove", hold);
    node.removeEventListener("dblclick", twice);
  };
};
