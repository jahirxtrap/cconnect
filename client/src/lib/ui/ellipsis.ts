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

export const middleEllipsis = (text: string) => (span: HTMLElement) => {
  const fit = () => {
    span.textContent = text;
    if (span.scrollWidth <= span.clientWidth) return;
    let low = 1;
    let high = [...text].length - 1;
    while (low < high) {
      const room = Math.ceil((low + high) / 2);
      span.textContent = middleCut(text, room);
      if (span.scrollWidth <= span.clientWidth) low = room;
      else high = room - 1;
    }
    span.textContent = middleCut(text, low);
  };
  const observer = new ResizeObserver(fit);
  observer.observe(span.parentElement ?? span);
  fit();
  return () => observer.disconnect();
};
