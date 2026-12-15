export const ELLIPSIS = "…";

export const START_ELLIPSIS_CLASS = "overflow-hidden text-ellipsis [direction:rtl]";

export const middleCut = (text: string, room: number): string => {
  const glyphs = [...text];
  if (glyphs.length <= room) return text;
  if (room <= 1) return ELLIPSIS.slice(0, Math.max(0, room));
  const head = Math.ceil((room - 1) / 2);
  return `${glyphs.slice(0, head).join("")}${ELLIPSIS}${glyphs.slice(glyphs.length - (room - 1 - head)).join("")}`;
};

export const wordCut = (text: string, limit: number): string => {
  const glyphs = [...text];
  if (glyphs.length <= limit) return text;
  const cut = glyphs.slice(0, limit - 1).join("");
  const space = cut.lastIndexOf(" ");
  return `${(space > 0 ? cut.slice(0, space) : cut).trimEnd()}${ELLIPSIS}`;
};

export const middleEllipsis = (span: HTMLElement, text: string) => {
  let current = text;
  const fit = () => {
    span.textContent = current;
    if (span.scrollWidth <= span.clientWidth) return;
    let low = 1;
    let high = [...current].length - 1;
    while (low < high) {
      const room = Math.ceil((low + high) / 2);
      span.textContent = middleCut(current, room);
      if (span.scrollWidth <= span.clientWidth) low = room;
      else high = room - 1;
    }
    span.textContent = middleCut(current, low);
  };
  const observer = new ResizeObserver(fit);
  observer.observe(span.parentElement ?? span);
  fit();
  return {
    update(next: string) {
      current = next;
      fit();
    },
    destroy: () => observer.disconnect(),
  };
};
