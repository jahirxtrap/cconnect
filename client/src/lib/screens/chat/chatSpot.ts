export interface ChatSpot {
  row: string;
  offset: number;
}

const ROW = "[data-mid]";

const offsetIn = (viewport: HTMLElement, row: Element) =>
  row.getBoundingClientRect().top - viewport.getBoundingClientRect().top;

const rowAt = (rows: HTMLCollection, line: number): HTMLElement | undefined => {
  let low = 0;
  let high = rows.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (rows[middle].getBoundingClientRect().bottom > line) high = middle;
    else low = middle + 1;
  }
  while (low < rows.length && !rows[low].matches(ROW)) low++;
  return rows[low] as HTMLElement | undefined;
};

export const firstSpot = (viewport: HTMLElement, rows: HTMLCollection): ChatSpot | null => {
  const row = rowAt(rows, viewport.getBoundingClientRect().top);
  return row?.dataset.mid ? { row: row.dataset.mid, offset: offsetIn(viewport, row) } : null;
};

export const middleRow = (viewport: HTMLElement, rows: HTMLCollection): string | null => {
  const { top, bottom } = viewport.getBoundingClientRect();
  return rowAt(rows, (top + bottom) / 2)?.dataset.mid ?? null;
};

export const topOf = (viewport: HTMLElement, { row, offset }: ChatSpot): number | null => {
  const node = viewport.querySelector(`[data-mid="${row}"]`);
  return node ? viewport.scrollTop + offsetIn(viewport, node) - offset : null;
};
