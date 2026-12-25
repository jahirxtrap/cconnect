interface Tab {
  id: string;
}

export type Opening = "blank" | "beside" | "background";

const LAST = 9;

/** The tab a digit from 1 to 9 stands for, the last one for 9. */
export const tabByDigit = <T>(tabs: T[], digit: number): T | undefined => (digit === LAST ? tabs.at(-1) : tabs[digit - 1]);

/** Where a new tab goes and where closing one leads. */
export class TabOpeners {
  #from = new Map<string, string>();
  #blank = new Set<string>();
  #left = new Map<string, string>();

  /** The tabs with a new one: last when blank, else right after the one it was opened from. */
  add<T extends Tab>(tabs: T[], tab: T, from: Tab | null | undefined, opening: Opening): T[] {
    if (opening !== "background") {
      this.picked(tab.id, from?.id);
      for (const [id, opener] of this.#from) if (opener === from?.id) this.#from.delete(id);
    }
    const at = opening === "blank" ? tabs.length : this.#placeAfter(tabs, from);
    if (from) this.#from.set(tab.id, from.id);
    if (opening === "blank") this.#blank.add(tab.id);
    return [...tabs.slice(0, at), tab, ...tabs.slice(at)];
  }

  #placeAfter(tabs: Tab[], from: Tab | null | undefined): number {
    let at = tabs.findIndex((item) => item.id === from?.id) + 1;
    if (!at) return tabs.length;
    while (at < tabs.length && this.#from.get(tabs[at].id) === from?.id) at++;
    return at;
  }

  /** Going to another tab keeps a single step back and ends the opener of the blank ones. */
  picked(id: string, left: string | null | undefined) {
    if (id === left) return;
    for (const blank of this.#blank) this.#from.delete(blank);
    this.#blank.clear();
    if (!left) return;
    this.#left.delete(left);
    this.#left.set(id, left);
  }

  /** The tab to show once `id` leaves its group: the one left for it, one of its family or the next. */
  after(id: string, group: Tab[]): string | null {
    const from = this.#from.get(id);
    const at = group.findIndex((tab) => tab.id === id);
    const near = [...group.slice(at + 1), ...group.slice(0, at).reverse()];
    const openedBy = (opener: string | undefined) => (opener ? near.find((tab) => this.#from.get(tab.id) === opener) : undefined);
    const known = (other: string | undefined) => near.find((tab) => tab.id === other);
    const next = known(this.#left.get(id)) ?? openedBy(id) ?? openedBy(from) ?? known(from) ?? near[0];
    this.#left.delete(id);
    this.#from.delete(id);
    this.#blank.delete(id);
    for (const [child, opener] of this.#from) {
      if (opener !== id) continue;
      if (from) this.#from.set(child, from);
      else this.#from.delete(child);
    }
    return next?.id ?? null;
  }
}
