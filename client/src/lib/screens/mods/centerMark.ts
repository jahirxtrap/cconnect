const RULER_PX = 100;
const CAPITAL = "H";

const rises = new Map<string, Promise<number>>();

const measure = async (style: string, family: string, mark: string): Promise<number> => {
  const font = `${style} ${RULER_PX}px ${family}`;
  await document.fonts.load(font, mark).catch(() => null);
  const ruler = document.createElement("canvas").getContext("2d");
  if (!ruler) return 0;
  ruler.font = font;
  const centerOf = (text: string) => {
    const ink = ruler.measureText(text);
    return (ink.actualBoundingBoxAscent - ink.actualBoundingBoxDescent) / 2;
  };
  return (centerOf(CAPITAL) - centerOf(mark)) / RULER_PX;
};

export const centerMark = (node: HTMLElement) => {
  const { fontStyle, fontWeight, fontFamily } = getComputedStyle(node);
  const mark = [...(node.textContent ?? "")][0] ?? "";
  const style = `${fontStyle} ${fontWeight}`;
  const key = `${style}|${fontFamily}|${mark}`;
  let rise = rises.get(key);
  if (!rise) rises.set(key, (rise = measure(style, fontFamily, mark)));
  void rise.then((em) => (node.style.top = `${-em}em`));
};
