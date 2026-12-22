import type { LucideIcon } from "@lucide/svelte";
import { mount, unmount } from "svelte";

export { default as WaitingIcon } from "@lucide/svelte/icons/clock-fading";
export { default as QueuedIcon } from "@lucide/svelte/icons/hourglass";

export type IconSource = LucideIcon;

const LUCIDE_SVG = "svg.lucide-icon";

const drawn = new Map<IconSource, Map<string, string | null>>();

const draw = (icon: IconSource, props: Record<string, unknown>): string | null => {
  const host = document.createElement("div");
  const instance = mount(icon, { target: host, props });
  const markup = host.querySelector(LUCIDE_SVG)?.outerHTML ?? null;
  void unmount(instance);
  return markup;
};

export const iconMarkup = (icon: IconSource, props: Record<string, unknown>): string | null => {
  if (Object.values(props).some((value) => typeof value === "function")) return null;
  const key = JSON.stringify(props);
  let byProps = drawn.get(icon);
  if (!byProps) drawn.set(icon, (byProps = new Map()));
  if (!byProps.has(key)) byProps.set(key, draw(icon, props));
  return byProps.get(key) ?? null;
};
