import { untrack } from "svelte";
import type { Refresh } from "$lib/data/refresh.svelte";
import { MILLIS_PER_SECOND } from "$lib/data/time";
import { isTouch } from "$lib/platform";
import type { SpinnerHold } from "./CenteredProgress.svelte";

export const PULL_REACH = 80;

const RESISTANCE = 0.5;
const STIFFNESS = 1500;
const SETTLED = 0.999;
const OVERSHOOT = 2;
const DAMPING = 4;
const ARC_START = 0.4;
const ARC_TURNS = 0.8;
const TURN_START = -0.25;
const TURN_SPAN = 0.4;
const TURN_SCALE = 0.5;
const FULL_TURN = 360;
const TOP = 90;
const HALF = 2;

const progressOf = (pulled: number) => (pulled * RESISTANCE) / PULL_REACH;

const tensionOf = (progress: number) => {
  const overshoot = Math.min(Math.max(progress - 1, 0), OVERSHOOT);
  return overshoot - (overshoot * overshoot) / DAMPING;
};

export class PullState {
  fraction = $state(0);
  progress = $state(0);
  dragging = $state(false);
  held = $state(false);
  #frame = 0;
  #animating = false;

  get animating() {
    return this.#animating;
  }

  get arc(): SpinnerHold {
    const sweep = Math.max(Math.min(1, this.progress) - ARC_START, 0) / (1 - ARC_START);
    const start = (TURN_START + TURN_SPAN * sweep + tensionOf(this.progress)) * TURN_SCALE * FULL_TURN;
    return { sweep, turn: start + (sweep * ARC_TURNS * FULL_TURN) / HALF + TOP };
  }

  drag(distance: number) {
    this.dragging = true;
    this.held = true;
    this.progress = progressOf(distance);
    this.fraction = Math.min(this.progress, 1) + tensionOf(this.progress);
  }

  release(distance: number): boolean {
    this.dragging = false;
    return progressOf(distance) > 1;
  }

  settle(target: number) {
    cancelAnimationFrame(this.#frame);
    if (target > 0) this.held = false;
    const from = untrack(() => this.fraction);
    if (from === target) {
      this.#land(target);
      return;
    }
    this.#animating = true;
    const omega = Math.sqrt(STIFFNESS);
    const started = performance.now();
    const step = (now: number) => {
      const elapsed = (now - started) / MILLIS_PER_SECOND;
      const progress = 1 - (1 + omega * elapsed) * Math.exp(-omega * elapsed);
      if (progress >= SETTLED) {
        this.#land(target);
        return;
      }
      this.fraction = from + (target - from) * progress;
      this.#frame = requestAnimationFrame(step);
    };
    this.#frame = requestAnimationFrame(step);
  }

  dispose() {
    cancelAnimationFrame(this.#frame);
  }

  #land(target: number) {
    this.fraction = target;
    this.#animating = false;
    if (target === 0) this.held = false;
  }
}

export interface Pullable {
  refresh?: Refresh;
  pullable?: boolean;
}

export const usePull = (source: () => Pullable) => {
  const pull = new PullState();
  let tracking = false;
  let distance = 0;
  let lastY = 0;

  const enabled = () => isTouch && !!source().refresh && source().pullable === true;

  const letGo = () => {
    const pulled = distance;
    tracking = false;
    distance = 0;
    return pulled;
  };

  const onStart = (event: TouchEvent) => {
    if (!enabled() || source().refresh?.running || pull.animating) return;
    lastY = event.touches[0].clientY;
    distance = 0;
    tracking = true;
  };

  const onMove = (event: TouchEvent) => {
    if (!tracking) return;
    if (!enabled()) {
      letGo();
      pull.release(0);
      return;
    }
    const y = event.touches[0].clientY;
    const delta = y - lastY;
    lastY = y;
    if (distance === 0 && (delta <= 0 || (event.currentTarget as HTMLElement).scrollTop > 0)) return;
    distance = Math.max(0, distance + delta);
    pull.drag(distance);
    if (distance > 0) event.preventDefault();
  };

  const onEnd = () => {
    if (tracking && pull.release(letGo())) void source().refresh?.run();
  };

  const touches = (node: HTMLElement) => {
    node.addEventListener("touchstart", onStart, { passive: true });
    node.addEventListener("touchmove", onMove, { passive: false });
    node.addEventListener("touchend", onEnd);
    node.addEventListener("touchcancel", onEnd);
    return () => {
      node.removeEventListener("touchstart", onStart);
      node.removeEventListener("touchmove", onMove);
      node.removeEventListener("touchend", onEnd);
      node.removeEventListener("touchcancel", onEnd);
    };
  };

  $effect(() => {
    if (pull.dragging) return;
    pull.settle(source().refresh?.running ? 1 : 0);
  });

  $effect(() => () => pull.dispose());

  return { pull, touches };
};
