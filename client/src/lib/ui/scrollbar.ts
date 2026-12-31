import { isTouch } from "$lib/platform";
import { followPointer } from "./followPointer";
import { swallowClick } from "./pointerGestures";
import { MOUSE_SLOP } from "./press";

const borderWidth = (node: HTMLElement) => {
  const style = getComputedStyle(node);
  return parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth);
};

export const scrollbarWidth = (node: HTMLElement, border = borderWidth(node)) => {
  if (node.scrollHeight <= node.clientHeight) return 0;
  return Math.max(0, node.offsetWidth - node.clientWidth - border);
};

const PROBE_SIZE = 100;
const THIN_CLASS = "scrollbar-thin";

export const nativeScrollbarWidth = (className = ""): number => {
  const probe = document.createElement("div");
  const content = document.createElement("div");
  probe.className = className;
  probe.style.cssText = `position:absolute;visibility:hidden;width:${PROBE_SIZE}px;height:${PROBE_SIZE}px;overflow-y:scroll`;
  content.style.height = `${PROBE_SIZE * 2}px`;
  probe.append(content);
  document.body.append(probe);
  const width = scrollbarWidth(probe);
  probe.remove();
  return width;
};

export const publishScrollbars = () => {
  const root = document.documentElement;
  const width = nativeScrollbarWidth();
  root.toggleAttribute("data-scrollbars", width > 0);
  root.style.setProperty("--scrollbar-auto", `${width}px`);
  root.style.setProperty("--scrollbar-thin", `${nativeScrollbarWidth(THIN_CLASS)}px`);
};

export const HSCROLL_CLASS = "no-scrollbar overflow-x-auto";

export const SCROLL_ROW_CLASS = `${HSCROLL_CLASS} rounded-full`;

export const ROW_VIEWPORT_CLASS = "rounded-viewport px-(--viewport-inset) [--viewport-radius:var(--radius-md)]";

export const LIST_VIEWPORT_CLASS = `${ROW_VIEWPORT_CLASS} [--viewport-inset:calc(var(--spacing)*2)]`;

export const CARD_SCROLL_CLASS = `${ROW_VIEWPORT_CLASS} [--viewport-inset:calc(var(--spacing)*1)] my-1 min-h-0 flex-1 overflow-x-hidden overflow-y-auto`;

export const TEXT_VIEWPORT_CLASS = "rounded-viewport [--viewport-inset:0px]";

export const CAPPED_HEIGHT_CLASS = "max-h-75";

export const scrollableAbove = (from: Element | null) => {
  let node = from as HTMLElement | null;
  while (node) {
    const overflow = getComputedStyle(node).overflowY;
    if (overflow === "auto" || overflow === "scroll") return node;
    node = node.parentElement;
  }
  return null;
};

export interface ScrollbarOptions {
  touchIndicator?: boolean;
  wheel?: boolean;
}

const HIT_MARGIN = 4;
const SLEEP_MS = 900;

const scrolled = new WeakSet<HTMLElement>();

type Measure = () => () => void;

const due = new Set<Measure>();
let frame = 0;

const drawDue = () => {
  frame = 0;
  const measures = [...due];
  due.clear();
  const draws = measures.map((measure) => measure());
  for (const draw of draws) draw();
};

const nextFrame = (measure: Measure) => {
  due.add(measure);
  frame ||= requestAnimationFrame(drawDue);
};

const piece = (className: string, ...children: HTMLElement[]) => {
  const element = document.createElement("div");
  element.className = className;
  element.append(...children);
  return element;
};

export const hscrollbar = ({ touchIndicator = false, wheel = false }: ScrollbarOptions = {}) => (node: HTMLElement) => {
  if (scrolled.has(node)) return;
  scrolled.add(node);

  const drawn = !isTouch || touchIndicator;
  const thumb = piece("scroll-thumb");
  const rail = piece("scroll-rail", thumb);
  const lane = piece("scroll-lane", rail);
  node.append(lane);
  node.toggleAttribute("data-scroll-lane", true);

  let hovered = false;
  let dragging = false;
  let awake = false;
  let sleep: ReturnType<typeof setTimeout> | null = null;

  const contentWidth = () => {
    let end = 0;
    for (const child of node.children) {
      if (child === lane || !(child instanceof HTMLElement)) continue;
      end = Math.max(end, child.offsetLeft + Math.max(child.offsetWidth, child.scrollWidth));
    }
    if (end) end += parseFloat(getComputedStyle(node).paddingRight) || 0;
    else {
      lane.style.display = "none";
      end = node.scrollWidth;
      lane.style.display = "";
    }
    return Math.max(end, node.clientWidth);
  };

  const measure = () => {
    const viewport = node.clientWidth;
    const content = contentWidth();
    const size = (viewport / content) * viewport;
    return { viewport, content, size, max: content - viewport, track: Math.max(viewport - size, 1) };
  };

  const render = () => {
    const { viewport, content, size, max } = measure();
    const { scrollLeft, scrollTop } = node;
    const hidden = !drawn || max <= 1;
    const inset = hidden ? 0 : parseFloat(getComputedStyle(node).paddingLeft) || 0;
    return () => {
      const left = Math.min(scrollLeft, max);
      if (left < scrollLeft) node.scrollLeft = left;
      const held = !hidden && (hovered || dragging);
      lane.hidden = hidden;
      node.style.cursor = held ? "pointer" : "";
      if (hidden) return;
      lane.style.width = `${content}px`;
      lane.style.bottom = `${-scrollTop}px`;
      rail.style.left = `${-inset}px`;
      rail.style.width = `${viewport}px`;
      thumb.classList.toggle("shown", awake || held);
      thumb.classList.toggle("held", held);
      thumb.style.width = `${size}px`;
      thumb.style.transform = `translateX(${(left / max) * (viewport - size)}px)`;
    };
  };

  const schedule = () => nextFrame(render);

  const wake = () => {
    awake = true;
    if (sleep !== null) clearTimeout(sleep);
    sleep = setTimeout(() => {
      sleep = null;
      awake = false;
      schedule();
    }, SLEEP_MS);
    schedule();
  };

  const hover = (over: boolean) => {
    if (over === hovered) return;
    hovered = over;
    schedule();
  };

  const grabbable = (event: PointerEvent) => {
    if (!drawn || event.pointerType === "touch" || measure().max <= 1) return false;
    const band = thumb.getBoundingClientRect();
    return event.clientY >= band.top - HIT_MARGIN && event.clientY <= band.bottom + HIT_MARGIN;
  };

  const onPointerMove = (event: PointerEvent) => {
    if (!dragging) hover(grabbable(event));
  };

  const onPointerLeave = () => hover(false);

  let release = () => {};

  const onPointerDown = (press: PointerEvent) => {
    if (press.button !== 0 || !grabbable(press)) return;
    press.preventDefault();
    press.stopPropagation();
    const { size, max, track } = measure();
    const left = node.getBoundingClientRect().left;
    const offset = (node.scrollLeft / max) * track;
    const local = press.clientX - left;
    const grab = local >= offset && local <= offset + size ? local - offset : size / 2;
    let moved = false;

    const follow = (event: PointerEvent) => {
      moved ||= Math.abs(event.clientX - press.clientX) > MOUSE_SLOP;
      node.scrollLeft = (Math.min(Math.max(event.clientX - left - grab, 0), track) / track) * max;
    };

    const unfollow = followPointer(
      follow,
      () => {
        release();
        if (moved) swallowClick();
      },
      true,
    );
    release = () => {
      unfollow();
      release = () => {};
      dragging = false;
      schedule();
    };
    dragging = true;
    follow(press);
    schedule();
  };

  const onWheel = (event: WheelEvent) => {
    if (!event.deltaY || measure().max <= 1) return;
    event.preventDefault();
    node.scrollLeft += event.deltaY;
  };

  const resize = new ResizeObserver(schedule);
  resize.observe(node);
  const mutation = new MutationObserver(schedule);
  mutation.observe(node, { childList: true, subtree: true, characterData: true });

  node.addEventListener("scroll", wake, { passive: true });
  node.addEventListener("pointermove", onPointerMove);
  node.addEventListener("pointerleave", onPointerLeave);
  node.addEventListener("pointerdown", onPointerDown, true);
  if (wheel) node.addEventListener("wheel", onWheel, { passive: false });
  schedule();

  return () => {
    release();
    scrolled.delete(node);
    due.delete(render);
    if (sleep !== null) clearTimeout(sleep);
    resize.disconnect();
    mutation.disconnect();
    node.removeEventListener("scroll", wake);
    node.removeEventListener("pointermove", onPointerMove);
    node.removeEventListener("pointerleave", onPointerLeave);
    node.removeEventListener("pointerdown", onPointerDown, true);
    node.removeEventListener("wheel", onWheel);
    node.style.cursor = "";
    node.toggleAttribute("data-scroll-lane", false);
    lane.remove();
  };
};
