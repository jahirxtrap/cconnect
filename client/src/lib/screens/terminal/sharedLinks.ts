import type { IBufferLine, ILink, ILinkProvider, Terminal } from "@xterm/xterm";

const REACH = 8;
const TRAILING = /[.,;:!?]+$/;
const ADDRESS_CHARS = "[^\\s\"'<>`()\\[\\]{}]+";

interface Cell {
  char: string;
  x: number;
  y: number;
}

interface LinkHandlers {
  activate: (event: MouseEvent, uri: string) => void;
  hover: (event: MouseEvent, uri: string) => void;
  leave: () => void;
}

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const reachesEdge = (line: IBufferLine, columns: number) => {
  const chars = line.getCell(columns - 1)?.getChars() ?? "";
  return chars !== "" && chars !== " ";
};

const cellsOf = (line: IBufferLine, row: number, columns: number, continued: boolean): Cell[] => {
  const cells: Cell[] = [];
  for (let x = 0; x < columns; x++) {
    const cell = line.getCell(x);
    if (!cell || cell.getWidth() === 0) continue;
    cells.push({ char: cell.getChars() || " ", x: x + 1, y: row + 1 });
  }
  if (!continued) return cells;
  const start = cells.findIndex((cell) => cell.char !== " ");
  return start < 0 ? [] : cells.slice(start);
};

export const sharedLinkProvider = (term: Terminal, scheme: () => string, handlers: LinkHandlers): ILinkProvider => ({
  provideLinks(bufferLine, callback) {
    const prefix = scheme();
    const buffer = term.buffer.active;
    const columns = term.cols;
    const row = bufferLine - 1;
    const joins = (index: number) => {
      const line = buffer.getLine(index);
      return !!line && (!!buffer.getLine(index + 1)?.isWrapped || reachesEdge(line, columns));
    };
    if (!prefix || !buffer.getLine(row)) return callback(undefined);
    let first = row;
    while (first > 0 && row - first < REACH && joins(first - 1)) first--;
    let last = row;
    while (last - row < REACH && buffer.getLine(last + 1) && joins(last)) last++;
    const cells: Cell[] = [];
    for (let index = first; index <= last; index++) {
      const line = buffer.getLine(index);
      if (line) cells.push(...cellsOf(line, index, columns, index > first && !line.isWrapped));
    }
    const owner: number[] = [];
    let text = "";
    cells.forEach((cell, index) => {
      text += cell.char;
      for (let count = 0; count < cell.char.length; count++) owner.push(index);
    });
    const links: ILink[] = [];
    for (const match of text.matchAll(new RegExp(`${escaped(prefix)}/${ADDRESS_CHARS}`, "g"))) {
      const uri = match[0].replace(TRAILING, "");
      const start = cells[owner[match.index]];
      const end = cells[owner[match.index + uri.length - 1]];
      if (!start || !end || start.y > bufferLine || end.y < bufferLine) continue;
      links.push({
        range: { start: { x: start.x, y: start.y }, end: { x: end.x, y: end.y } },
        text: uri,
        activate: handlers.activate,
        hover: handlers.hover,
        leave: handlers.leave,
      });
    }
    callback(links.length ? links : undefined);
  },
});
