const SAME_SIZE = 0.01;

export function keepDeviceSized(canvas: HTMLCanvasElement | null): MutationObserver | null {
  if (!canvas) return null;
  const size = (style: "width" | "height", pixels: number) => {
    const exact = pixels / window.devicePixelRatio;
    if (pixels > 0 && Math.abs(parseFloat(canvas.style[style]) - exact) >= SAME_SIZE) canvas.style[style] = `${exact}px`;
  };
  const fit = () => {
    size("width", canvas.width);
    size("height", canvas.height);
  };
  const observer = new MutationObserver(fit);
  observer.observe(canvas, { attributes: true, attributeFilter: ["width", "height", "style"] });
  fit();
  return observer;
}
