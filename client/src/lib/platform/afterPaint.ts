export const afterPaint = (work: () => void) => {
  requestAnimationFrame(() => setTimeout(work));
};
