import type { Mermaid } from "mermaid";
import { cleanDrawing } from "./drawing";

export interface DiagramLook {
  dark: boolean;
  font: string;
}

const PAINT = [
  "fill",
  "fill-opacity",
  "stroke",
  "stroke-width",
  "stroke-opacity",
  "stroke-dasharray",
  "stroke-linecap",
  "stroke-linejoin",
  "opacity",
  "font-family",
  "font-size",
  "font-weight",
  "font-style",
  "text-anchor",
  "dominant-baseline",
  "text-decoration-line",
];
const TAG_WITHOUT_PAINT = /^(style|title|desc|metadata)$/i;

let library: Promise<Mermaid> | null = null;
let drawn = 0;
let queue: Promise<unknown> = Promise.resolve();

const mermaid = (): Promise<Mermaid> => {
  if (!library) {
    library = import("mermaid").then((module) => module.default);
    library.catch(() => (library = null));
  }
  return library;
};

/** The same drawing with its style sheet turned into attributes, so it looks the same anywhere. */
const selfContained = (markup: string): string => {
  const svg = cleanDrawing(markup);
  if (!svg) throw new Error("no drawing");
  const host = document.createElement("div");
  host.style.cssText = "position:fixed;visibility:hidden;pointer-events:none";
  host.append(svg);
  document.body.append(host);
  try {
    const nodes = [svg, ...svg.querySelectorAll<SVGElement>("*")].filter((node) => !TAG_WITHOUT_PAINT.test(node.tagName));
    const paints = nodes.map((node) => {
      const style = getComputedStyle(node);
      return PAINT.map((name) => style.getPropertyValue(name));
    });
    nodes.forEach((node, index) => {
      PAINT.forEach((name, at) => {
        if (paints[index][at]) node.setAttribute(name, paints[index][at]);
      });
      node.removeAttribute("style");
      node.removeAttribute("class");
    });
    svg.querySelectorAll("style").forEach((style) => style.remove());
    return svg.outerHTML;
  } finally {
    host.remove();
  }
};

const draw = async (source: string, { dark, font }: DiagramLook): Promise<string> => {
  const engine = await mermaid();
  engine.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    suppressErrorRendering: true,
    theme: dark ? "dark" : "default",
    fontFamily: font,
  });
  const { svg } = await engine.render(`diagram-${++drawn}`, source);
  return selfContained(svg);
};

/** The SVG of a Mermaid diagram; one with a mistake is refused. */
export const drawDiagram = (source: string, look: DiagramLook): Promise<string> => {
  const turn = queue.then(() => draw(source, look));
  queue = turn.catch(() => undefined);
  return turn;
};
