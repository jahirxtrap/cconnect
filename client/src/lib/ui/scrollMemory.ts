import { tick } from "svelte";

const positions = new Map<string, number>();

export const rememberScroll = (node: HTMLElement, key: string) => {
  let left = false;
  const save = () => positions.set(key, node.scrollTop);
  void tick().then(() => {
    if (left) return;
    node.scrollTop = positions.get(key) ?? 0;
    node.addEventListener("scroll", save, { passive: true });
  });
  return () => {
    left = true;
    node.removeEventListener("scroll", save);
  };
};

export const scrollMemory = (key: string) => (node: HTMLElement) => rememberScroll(node, key);
