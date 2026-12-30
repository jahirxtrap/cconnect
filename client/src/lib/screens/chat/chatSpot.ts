export interface ChatSpot {
  row: string;
  offset: number;
}

const ROW = "[data-mid]";

const offsetIn = (viewport: HTMLElement, row: Element) =>
  row.getBoundingClientRect().top - viewport.getBoundingClientRect().top;

export const firstSpot = (viewport: HTMLElement, rows: HTMLCollection): ChatSpot | null => {
  const top = viewport.getBoundingClientRect().top;
  let low = 0;
  let high = rows.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (rows[middle].getBoundingClientRect().bottom > top) high = middle;
    else low = middle + 1;
  }
  while (low < rows.length && !rows[low].matches(ROW)) low++;
  const row = rows[low] as HTMLElement | undefined;
  return row?.dataset.mid ? { row: row.dataset.mid, offset: offsetIn(viewport, row) } : null;
};

export const topOf = (viewport: HTMLElement, { row, offset }: ChatSpot): number | null => {
  const node = viewport.querySelector(`[data-mid="${row}"]`);
  return node ? viewport.scrollTop + offsetIn(viewport, node) - offset : null;
};
