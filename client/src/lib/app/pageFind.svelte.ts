import type { FindResult } from "$lib/ui/FindBar.svelte";
import { lastFind } from "$lib/ui/lastFind";
import { personScrolls } from "$lib/ui/personScroll";

const MATCHES = "cconnect-find";
const ACTIVE = "cconnect-find-active";
const SKIPPED = "script, style, template, [inert]";

const visibleText = (root: Node, skip: Element | null): Text[] => {
  const nodes: Text[] = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (node) => {
      const parent = node.parentElement;
      if (!parent || !node.nodeValue?.trim() || skip?.contains(parent) || parent.closest(SKIPPED))
        return NodeFilter.FILTER_REJECT;
      return parent.checkVisibility({ visibilityProperty: true, opacityProperty: true })
        ? NodeFilter.FILTER_ACCEPT
        : NodeFilter.FILTER_REJECT;
    },
  });
  while (walker.nextNode()) nodes.push(walker.currentNode as Text);
  return nodes;
};

const matchesIn = (node: Text, query: string): Range[] => {
  const raw = node.nodeValue ?? "";
  const folded = raw.toLowerCase();
  const text = folded.length === raw.length ? folded : raw;
  const ranges: Range[] = [];
  for (let at = text.indexOf(query); at >= 0; at = text.indexOf(query, at + query.length)) {
    const range = document.createRange();
    range.setStart(node, at);
    range.setEnd(node, at + query.length);
    ranges.push(range);
  }
  return ranges;
};

const firstInView = (ranges: Range[]): number => {
  const tops = ranges.map((range) => range.getBoundingClientRect().top);
  const shown = tops.findIndex((top) => top >= 0 && top < innerHeight);
  return shown >= 0 ? shown : Math.max(tops.findIndex((top) => top >= 0), 0);
};

class PageFind {
  open = $state(false);
  request = $state(0);
  query = $state("");
  found = $state<FindResult | null>(null);
  bar = $state<HTMLDivElement | null>(null);

  #ranges: Range[] = [];
  #matches: Highlight | null = null;
  #active: Highlight | null = null;
  #observer: MutationObserver | null = null;
  #frame = 0;

  show() {
    if (!this.open) this.query = lastFind.query;
    this.open = true;
    this.request++;
    document.documentElement.dataset.finding = "";
    this.#matches ??= new Highlight();
    this.#active ??= new Highlight();
    CSS.highlights.set(MATCHES, this.#matches);
    CSS.highlights.set(ACTIVE, this.#active);
  }

  close() {
    this.open = false;
    delete document.documentElement.dataset.finding;
    this.#stopWatching();
    this.query = "";
    this.found = null;
    this.#ranges = [];
    this.#matches?.clear();
    this.#active?.clear();
    CSS.highlights.delete(MATCHES);
    CSS.highlights.delete(ACTIVE);
  }

  edit(value: string) {
    this.query = lastFind.query = value;
    this.#collect();
    this.#select(firstInView(this.#ranges), true);
    if (value) this.#watch();
    else this.#stopWatching();
  }

  step(forward: boolean) {
    if (!this.found) {
      this.edit(this.query);
      return;
    }
    const count = this.#ranges.length;
    if (!count) return;
    const current = this.found.index;
    this.#select(forward ? (current + 1) % count : (current - 1 + count) % count, true);
  }

  #collect() {
    const query = this.query.toLowerCase();
    this.#ranges = query ? visibleText(document.body, this.bar).flatMap((node) => matchesIn(node, query)) : [];
    this.#matches?.clear();
    for (const range of this.#ranges) this.#matches?.add(range);
  }

  #select(index: number, reveal: boolean) {
    const range = this.#ranges[index];
    this.found = this.query ? { index: range ? index : -1, count: this.#ranges.length } : null;
    this.#active?.clear();
    if (!range) return;
    this.#active?.add(range);
    if (!reveal) return;
    personScrolls();
    range.startContainer.parentElement?.scrollIntoView({ block: "center", inline: "nearest" });
  }

  #watch() {
    if (this.#observer) return;
    this.#observer = new MutationObserver(() => {
      if (this.#frame) return;
      this.#frame = requestAnimationFrame(() => {
        this.#frame = 0;
        const index = this.found?.index ?? 0;
        this.#collect();
        this.#select(Math.min(Math.max(index, 0), this.#ranges.length - 1), false);
      });
    });
    this.#observer.observe(document.body, { subtree: true, childList: true, characterData: true });
  }

  #stopWatching() {
    this.#observer?.disconnect();
    this.#observer = null;
    cancelAnimationFrame(this.#frame);
    this.#frame = 0;
  }
}

export const pageFind = new PageFind();
