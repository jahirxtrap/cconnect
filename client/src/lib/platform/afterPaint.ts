export const afterPaint = (work: () => void) => {
  requestAnimationFrame(() => setTimeout(work));
};

export const painted = () => new Promise<void>((resolve) => afterPaint(resolve));
