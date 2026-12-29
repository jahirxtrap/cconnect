import type { DocxDocument } from "@silurus/ooxml/docx";

type Draw = DocxDocument["renderPageToBitmap"];

interface Turn {
  page: number;
  wanted: () => boolean;
  start: () => Promise<void>;
  drop: () => void;
}

export const drawInTurns = (source: DocxDocument, current: () => number, sheetOf: (page: number) => unknown) => {
  const draw: Draw = source.renderPageToBitmap.bind(source);
  const distance = ({ page }: Turn) => Math.abs(page - current());
  const turns: Turn[] = [];
  let drawing = false;

  const advance = async () => {
    if (drawing) return;
    drawing = true;
    while (turns.length) {
      const [next] = turns.sort((one, other) => distance(one) - distance(other)).splice(0, 1);
      if (next.wanted()) await next.start();
      else next.drop();
    }
    drawing = false;
  };

  source.renderPageToBitmap = (page, options) =>
    new Promise((resolve, reject) => {
      const sheet = sheetOf(page);
      turns.push({
        page,
        wanted: () => sheetOf(page) === sheet,
        start: () => draw(page, options).then(resolve, reject),
        drop: () => reject(new Error("gone by")),
      });
      void advance();
    });
};
