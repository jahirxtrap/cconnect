import { strToU8, zipSync } from "fflate";
import { escapeHtml } from "$lib/data/escapeHtml";

const MARK = "{\\rtf";
const TOKEN = /\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|([^\\{}]+)/gy;
const LINE_ENDS = /[\r\n]/g;
const BLANKS = /\s+/g;
const HYPERLINK = /HYPERLINK\s+"([^"]+)"/;
const WEB = /^(?:https?|mailto):/i;
const CONTROLS = /[\0-\x08\x0b\x0c\x0e-\x1f]/g;

const OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006";
const PACKAGE = "http://schemas.openxmlformats.org/package/2006";

const CODEPAGES = new Set([1250, 1251, 1252, 1253, 1254, 1255, 1256, 1257, 1258]);

const TWIPS_PER_PIXEL = 15;
const EMU_PER_TWIP = 635;
const PERCENT = 100;
const DEFAULT_HALF_POINTS = 24;
const HIGHEST_UNIT = 0x10000;

const CHARSETS: Record<number, string> = {
  77: "macintosh",
  128: "shift_jis",
  129: "euc-kr",
  134: "gbk",
  136: "big5",
  161: "windows-1253",
  162: "windows-1254",
  163: "windows-1258",
  177: "windows-1255",
  178: "windows-1256",
  186: "windows-1257",
  204: "windows-1251",
  222: "windows-874",
  238: "windows-1250",
};

const SPECIAL: Record<string, string> = {
  tab: "\t",
  emdash: "\u2014",
  endash: "\u2013",
  emspace: "\u2003",
  enspace: "\u2002",
  qmspace: "\u2005",
  bullet: "\u2022",
  lquote: "\u2018",
  rquote: "\u2019",
  ldblquote: "\u201c",
  rdblquote: "\u201d",
  "~": "\u00a0",
  _: "\u2011",
  "\\": "\\",
  "{": "{",
  "}": "}",
};

const PICTURES: Record<string, string> = { pngblip: "png", jpegblip: "jpeg", emfblip: "emf", wmetafile: "wmf" };
const ALIGNMENTS: Record<string, string> = { ql: "left", qr: "right", qc: "center", qj: "both" };
const TAB_KINDS: Record<string, string> = { tqr: "right", tqc: "center", tqdec: "decimal" };
const TAB_LEADERS: Record<string, string> = { tldot: "dot", tlhyph: "hyphen", tlul: "underscore" };
const BORDER_KINDS: Record<string, string> = { brdrs: "single", brdrth: "thick", brdrdb: "double", brdrdot: "dotted", brdrdash: "dashed" };
const CELL_SIDES: Record<string, string> = { clbrdrt: "top", clbrdrl: "left", clbrdrb: "bottom", clbrdrr: "right" };

const READ = new Set(["fonttbl", "colortbl", "pict", "shppict", "shpinst", "field", "fldinst", "fldrslt"]);
const SKIPPED = new Set([
  "stylesheet", "info", "header", "headerl", "headerr", "headerf", "footer", "footerl", "footerr", "footerf", "footnote",
  "nonshppict", "object", "sp", "pn", "bkmkstart", "bkmkend", "xe", "tc", "listtable", "listoverridetable", "revtbl", "filetbl",
]);

interface Look {
  bold: boolean;
  italic: boolean;
  underlined: boolean;
  struck: boolean;
  capital: boolean;
  hidden: boolean;
  size: number;
  font: number;
  color: number;
  back: number;
  raised: string;
}

interface Shape {
  align: string;
  left: number;
  right: number;
  first: number;
  before: number;
  after: number;
  line: number;
  multiple: boolean;
  tabs: string[];
  tabbed: { kind: string; leader: string };
  inTable: boolean;
  newPage: boolean;
}

interface Group {
  look: Look;
  shape: Shape;
  place: string;
  skipped: boolean;
  fallback: number;
  link: string;
}

interface Cell {
  end: number;
  borders: string[];
  back: number;
  joins: string;
  vertical: string;
}

interface Row {
  start: number;
  cells: Cell[];
  held: string[][];
}

interface Picture {
  kind: string;
  hex: string;
  bytes: Uint8Array | null;
  sizes: Record<string, number>;
}

const PLAIN: Look = {
  bold: false,
  italic: false,
  underlined: false,
  struck: false,
  capital: false,
  hidden: false,
  size: DEFAULT_HALF_POINTS,
  font: 0,
  color: 0,
  back: 0,
  raised: "",
};

const BARE: Shape = {
  align: "",
  left: 0,
  right: 0,
  first: 0,
  before: 0,
  after: 0,
  line: 0,
  multiple: false,
  tabs: [],
  tabbed: { kind: "left", leader: "" },
  inTable: false,
  newPage: false,
};

const emptyCell = (): Cell => ({ end: 0, borders: [], back: 0, joins: "", vertical: "" });

const textOf = (value: string) => escapeHtml(value.replace(CONTROLS, ""));

const fromHex = (hex: string): Uint8Array =>
  Uint8Array.from({ length: hex.length >> 1 }, (_, index) => parseInt(hex.slice(index * 2, index * 2 + 2), 16));

export const isRtf = (bytes: ArrayBuffer): boolean =>
  new TextDecoder("latin1").decode(bytes.slice(0, MARK.length)) === MARK;

/** An RTF document as the Word one it stands for. */
export const rtfToDocx = (source: ArrayBuffer): ArrayBuffer => {
  const rtf = new TextDecoder("iso-8859-1").decode(source);
  const raw = new Uint8Array(source);
  const fonts = new Map<number, { name: string; charset: number }>();
  const colors: string[] = [];
  const page = { paperw: 12240, paperh: 15840, margl: 1800, margr: 1800, margt: 1440, margb: 1440 };
  const media: { name: string; bytes: Uint8Array }[] = [];
  const links = new Map<string, string>();
  const blocks: string[] = [];
  const stack: Group[] = [];

  let group: Group = { look: PLAIN, shape: BARE, place: "", skipped: false, fallback: 1, link: "" };
  let codepage = "windows-1252";
  let mainFont = 0;
  let starred = false;
  let unread = 0;
  let bytes: number[] = [];
  let runs: { props: string; link: string; body: string }[] = [];
  let instruction = "";
  let mixed = [0, 0, 0];
  let namedFont = 0;
  let picture = null as Picture | null;
  let rows: Row[] = [];
  let row: Row = { start: 0, cells: [], held: [] };
  let cell = emptyCell();
  let cellBlocks: string[] = [];
  let bordered = "";

  const relation = (url: string) => {
    if (!links.has(url)) links.set(url, `link${links.size + 1}`);
    return links.get(url);
  };

  const propsOf = (look: Look): string => {
    const font = fonts.get(look.font)?.name;
    return [
      font ? `<w:rFonts w:ascii="${textOf(font)}" w:hAnsi="${textOf(font)}" w:eastAsia="${textOf(font)}" w:cs="${textOf(font)}"/>` : "",
      look.bold ? "<w:b/>" : "",
      look.italic ? "<w:i/>" : "",
      look.capital ? "<w:caps/>" : "",
      look.struck ? "<w:strike/>" : "",
      colors[look.color] ? `<w:color w:val="${colors[look.color]}"/>` : "",
      `<w:sz w:val="${look.size}"/><w:szCs w:val="${look.size}"/>`,
      look.underlined ? '<w:u w:val="single"/>' : "",
      colors[look.back] ? `<w:shd w:val="clear" w:color="auto" w:fill="${colors[look.back]}"/>` : "",
      look.raised ? `<w:vertAlign w:val="${look.raised}"/>` : "",
    ].join("");
  };

  const addRun = (body: string) => {
    if (group.look.hidden) return;
    const props = propsOf(group.look);
    const last = runs.at(-1);
    if (last && last.props === props && last.link === group.link) last.body += body;
    else runs.push({ props, link: group.link, body });
  };

  const addText = (text: string) => {
    if (group.skipped || !text) return;
    if (group.place === "fldinst") instruction += text;
    else if (group.place === "fonttbl") {
      const [name] = text.split(";");
      const font = fonts.get(namedFont);
      if (font) font.name += name;
    } else if (group.place === "colortbl") {
      for (let left = text.split(";").length - 1; left > 0; left--) {
        colors.push(colors.length || mixed.some(Boolean) ? mixed.map((shade) => shade.toString(16).padStart(2, "0")).join("") : "");
        mixed = [0, 0, 0];
      }
    } else if (!group.place) {
      const pieces = text.split("\t").map((piece) => (piece ? `<w:t xml:space="preserve">${textOf(piece)}</w:t>` : ""));
      addRun(pieces.join("<w:tab/>"));
    }
  };

  const flush = () => {
    if (!bytes.length) return;
    const charset = fonts.get(group.look.font)?.charset ?? 0;
    const held = Uint8Array.from(bytes);
    bytes = [];
    addText(new TextDecoder(group.place === "fonttbl" ? codepage : (CHARSETS[charset] ?? codepage)).decode(held));
  };

  const paragraph = (): string => {
    const { shape } = group;
    const spacing = shape.line ? ` w:line="${Math.abs(shape.line)}" w:lineRule="${shape.multiple ? "auto" : shape.line < 0 ? "exact" : "atLeast"}"` : "";
    const indent = shape.first < 0 ? `w:hanging="${-shape.first}"` : `w:firstLine="${shape.first}"`;
    const props = [
      shape.newPage ? "<w:pageBreakBefore/>" : "",
      shape.tabs.length ? `<w:tabs>${shape.tabs.join("")}</w:tabs>` : "",
      `<w:spacing w:before="${shape.before}" w:after="${shape.after}"${spacing}/>`,
      `<w:ind w:left="${shape.left}" w:right="${shape.right}" ${indent}/>`,
      shape.align ? `<w:jc w:val="${shape.align}"/>` : "",
      `<w:rPr>${propsOf(group.look)}</w:rPr>`,
    ].join("");
    const body = runs.map((run) => {
      const written = `<w:r><w:rPr>${run.props}</w:rPr>${run.body}</w:r>`;
      return run.link ? `<w:hyperlink r:id="${relation(run.link)}">${written}</w:hyperlink>` : written;
    });
    runs = [];
    return `<w:p><w:pPr>${props}</w:pPr>${body.join("")}</w:p>`;
  };

  const closeTable = () => {
    if (!rows.length) return;
    const edges = [...new Set(rows.flatMap((one) => [one.start, ...one.cells.map(({ end }) => end)]))].sort((a, b) => a - b);
    const span = (from: number, to: number) => Math.max(1, edges.indexOf(to) - edges.indexOf(from));
    const written = rows.map(({ start, cells, held }) => {
      const drawn = cells.flatMap((one, index) => {
        if (one.joins === "side") return [];
        let last = index;
        while (cells[last + 1]?.joins === "side") last++;
        const from = index ? cells[index - 1].end : start;
        const props = [
          `<w:tcW w:w="${cells[last].end - from}" w:type="dxa"/><w:gridSpan w:val="${span(from, cells[last].end)}"/>`,
          one.joins === "top" ? '<w:vMerge w:val="restart"/>' : one.joins === "above" ? "<w:vMerge/>" : "",
          one.borders.length ? `<w:tcBorders>${one.borders.join("")}</w:tcBorders>` : "",
          colors[one.back] ? `<w:shd w:val="clear" w:color="auto" w:fill="${colors[one.back]}"/>` : "",
          one.vertical ? `<w:vAlign w:val="${one.vertical}"/>` : "",
        ];
        return `<w:tc><w:tcPr>${props.join("")}</w:tcPr>${held[index]?.join("") || "<w:p/>"}</w:tc>`;
      });
      return `<w:tr>${drawn.join("")}</w:tr>`;
    });
    const grid = edges.slice(1).map((edge, index) => `<w:gridCol w:w="${edge - edges[index]}"/>`);
    const width = edges[edges.length - 1] - edges[0];
    blocks.push(
      `<w:tbl><w:tblPr><w:tblW w:w="${width}" w:type="dxa"/><w:tblInd w:w="${edges[0]}" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>${grid.join("")}</w:tblGrid>${written.join("")}</w:tbl>`,
    );
    rows = [];
  };

  const endParagraph = () => {
    if (group.shape.inTable) {
      cellBlocks.push(paragraph());
      return;
    }
    closeTable();
    blocks.push(paragraph());
  };

  const endCell = () => {
    if (runs.length || !cellBlocks.length) cellBlocks.push(paragraph());
    row.held.push(cellBlocks);
    cellBlocks = [];
  };

  const endRow = () => {
    if (row.cells.length && row.held.length) rows.push({ ...row, cells: [...row.cells] });
    row = { ...row, held: [] };
    cellBlocks = [];
  };

  const endPicture = ({ kind, hex, bytes: given, sizes }: Picture) => {
    const content = given ?? fromHex(hex);
    if (!kind || !content.length) return;
    const side = (goal: string, own: string, scale: string) =>
      ((sizes[goal] || (sizes[own] ?? 0) * TWIPS_PER_PIXEL) * (sizes[scale] || PERCENT)) / PERCENT;
    const [width, height] = [side("picwgoal", "picw", "picscalex"), side("pichgoal", "pich", "picscaley")];
    if (width <= 0 || height <= 0) return;
    const fit = Math.min(1, (page.paperw - page.margl - page.margr) / width);
    const [cx, cy] = [width, height].map((twips) => Math.round(twips * fit * EMU_PER_TWIP));
    media.push({ name: `image${media.length + 1}.${kind}`, bytes: content });
    const id = media.length;
    addRun(
      `<w:drawing><wp:inline><wp:extent cx="${cx}" cy="${cy}"/><wp:docPr id="${id}" name="image${id}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="${id}" name="image${id}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="image${id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="${cx}" cy="${cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>`,
    );
  };

  const restyle = (change: Partial<Look>) => (group.look = { ...group.look, ...change });
  const reshape = (change: Partial<Shape>) => (group.shape = { ...group.shape, ...change });

  const enter = (word: string) => {
    if (word === "fldrslt") {
      const [, url = ""] = HYPERLINK.exec(instruction) ?? [];
      group.link = WEB.test(url) ? url : "";
    }
    if (word === "fldinst") instruction = "";
    if (word === "pict") picture = { kind: "", hex: "", bytes: null, sizes: {} };
    group.place = ["field", "fldrslt", "shppict", "shpinst"].includes(word) ? "" : word;
  };

  const LOOKS: Record<string, (on: boolean, value: number) => Partial<Look>> = {
    b: (bold) => ({ bold }),
    i: (italic) => ({ italic }),
    ul: (underlined) => ({ underlined }),
    ulnone: () => ({ underlined: false }),
    strike: (struck) => ({ struck }),
    caps: (capital) => ({ capital }),
    v: (hidden) => ({ hidden }),
    fs: (_on, size) => ({ size: size || DEFAULT_HALF_POINTS }),
    f: (_on, font) => ({ font }),
    cf: (_on, color) => ({ color }),
    cb: (_on, back) => ({ back }),
    chcbpat: (_on, back) => ({ back }),
    highlight: (_on, back) => ({ back }),
    super: () => ({ raised: "superscript" }),
    sub: () => ({ raised: "subscript" }),
    nosupersub: () => ({ raised: "" }),
    plain: () => ({ ...PLAIN, font: mainFont }),
  };

  const SHAPES: Record<string, (value: number) => Partial<Shape>> = {
    pard: () => BARE,
    li: (left) => ({ left }),
    ri: (right) => ({ right }),
    fi: (first) => ({ first }),
    sb: (before) => ({ before }),
    sa: (after) => ({ after }),
    sl: (line) => ({ line }),
    slmult: (multiple) => ({ multiple: multiple === 1 }),
    intbl: () => ({ inTable: true }),
    pagebb: () => ({ newPage: true }),
    tx: (at) => {
      const { kind, leader } = group.shape.tabbed;
      const tab = `<w:tab w:val="${kind}"${leader ? ` w:leader="${leader}"` : ""} w:pos="${at}"/>`;
      return { tabs: [...group.shape.tabs, tab], tabbed: BARE.tabbed };
    },
  };

  const CELLS: Record<string, (value: number) => void> = {
    trowd: () => {
      row = { start: 0, cells: [], held: row.held };
      cell = emptyCell();
    },
    trleft: (start) => (row.start = start),
    cellx: (end) => {
      row.cells.push({ ...cell, end });
      cell = emptyCell();
      bordered = "";
    },
    clcbpat: (back) => (cell.back = back),
    clmrg: () => (cell.joins = "side"),
    clvmgf: () => (cell.joins = "top"),
    clvmrg: () => (cell.joins = "above"),
    clvertalc: () => (cell.vertical = "center"),
    clvertalb: () => (cell.vertical = "bottom"),
  };

  const ENDS: Record<string, () => void> = {
    par: endParagraph,
    sect: endParagraph,
    line: () => addRun("<w:br/>"),
    page: () => addRun('<w:br w:type="page"/>'),
    cell: endCell,
    row: endRow,
    nestcell: () => addText("\t"),
    nestrow: endParagraph,
  };

  const control = (word: string, value: number | null) => {
    const named = word.toLowerCase();
    if (READ.has(word) || SKIPPED.has(word)) {
      if (SKIPPED.has(word)) group.skipped = true;
      else enter(word);
    } else if (starred) group.skipped = true;
    if (group.skipped) return;
    if (picture && group.place === "pict") {
      if (PICTURES[word]) picture.kind = PICTURES[word];
      else if (word.startsWith("pic") && value !== null) picture.sizes[word] = value;
      return;
    }
    if (group.place === "fonttbl") {
      if (word === "f") fonts.set((namedFont = value ?? 0), { name: "", charset: 0 });
      else if (word === "fcharset") fonts.get(namedFont)!.charset = value ?? 0;
      return;
    }
    if (group.place === "colortbl") {
      const shade = ["red", "green", "blue"].indexOf(word);
      if (shade >= 0) mixed[shade] = value ?? 0;
      return;
    }
    if (word === "ansicpg" && value) codepage = CODEPAGES.has(value) ? `windows-${value}` : codepage;
    else if (word === "deff") restyle({ font: (mainFont = value ?? 0) });
    else if (word === "uc") group.fallback = value ?? 1;
    else if (word in page) page[word as keyof typeof page] = value || page[word as keyof typeof page];
    else if (SPECIAL[word]) addText(SPECIAL[word]);
    else if (LOOKS[word]) restyle(LOOKS[word](value !== 0, value ?? 0));
    else if (SHAPES[word]) reshape(SHAPES[word](value ?? 0));
    else if (ALIGNMENTS[word]) reshape({ align: ALIGNMENTS[word] });
    else if (TAB_KINDS[word]) reshape({ tabbed: { ...group.shape.tabbed, kind: TAB_KINDS[word] } });
    else if (TAB_LEADERS[word]) reshape({ tabbed: { ...group.shape.tabbed, leader: TAB_LEADERS[word] } });
    else if (CELL_SIDES[word]) bordered = CELL_SIDES[word];
    else if (BORDER_KINDS[word] && bordered) cell.borders.push(`<w:${bordered} w:val="${BORDER_KINDS[word]}" w:sz="4" w:color="auto"/>`);
    else if (CELLS[word]) CELLS[word](value ?? 0);
    else if (ENDS[named]) ENDS[named]();
  };

  const takeChar = (code: number) => {
    if (unread > 0) unread--;
    else bytes.push(code);
  };

  const takeUnicode = (value: number) => {
    flush();
    addText(String.fromCharCode(value < 0 ? value + HIGHEST_UNIT : value));
    unread = group.fallback;
  };

  TOKEN.lastIndex = 0;
  for (let token = TOKEN.exec(rtf); token; token = TOKEN.exec(rtf)) {
    const [, word, number, hex, symbol, brace, text] = token;
    const value = number === undefined ? null : Number(number);
    if (text !== undefined) {
      if (picture && group.place === "pict" && !group.skipped) picture.hex += text.replace(BLANKS, "");
      else if (!group.skipped) for (const char of text.replace(LINE_ENDS, "")) takeChar(char.charCodeAt(0));
    } else if (hex !== undefined) {
      if (!group.skipped) takeChar(parseInt(hex, 16));
    } else if (word === "u" && value !== null) {
      takeUnicode(value);
    } else if (word === "bin" && value !== null && value > 0) {
      if (picture && !group.skipped) picture.bytes = raw.slice(TOKEN.lastIndex, TOKEN.lastIndex + value);
      TOKEN.lastIndex += value;
    } else {
      flush();
      unread = 0;
      if (brace === "{") stack.push({ ...group });
      else if (brace === "}") {
        if (picture && group.place === "pict" && stack.at(-1)?.place !== "pict") {
          const done = picture;
          picture = null;
          group.place = "";
          if (!group.skipped) endPicture(done);
        }
        group = stack.pop() ?? group;
      } else if (symbol !== "*") control(symbol === "\n" || symbol === "\r" ? "par" : (word ?? symbol), value);
      starred = symbol === "*";
    }
  }
  flush();
  if (runs.length) endParagraph();
  closeTable();

  const section = `<w:sectPr><w:pgSz w:w="${page.paperw}" w:h="${page.paperh}"/><w:pgMar w:top="${page.margt}" w:right="${page.margr}" w:bottom="${page.margb}" w:left="${page.margl}" w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>`;
  const relations = [
    ...media.map(({ name }, index) => `<Relationship Id="image${index + 1}" Type="${OFFICE}/relationships/image" Target="media/${name}"/>`),
    ...[...links].map(([url, id]) => `<Relationship Id="${id}" Type="${OFFICE}/relationships/hyperlink" Target="${textOf(url)}" TargetMode="External"/>`),
  ];
  const files = {
    "[Content_Types].xml": `<Types xmlns="${PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>${Object.values(PICTURES).map((kind) => `<Default Extension="${kind}" ContentType="image/${kind === "png" || kind === "jpeg" ? kind : `x-${kind}`}"/>`).join("")}<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>`,
    "_rels/.rels": `<Relationships xmlns="${PACKAGE}/relationships"><Relationship Id="document" Type="${OFFICE}/relationships/officeDocument" Target="word/document.xml"/></Relationships>`,
    "word/_rels/document.xml.rels": `<Relationships xmlns="${PACKAGE}/relationships">${relations.join("")}</Relationships>`,
    "word/document.xml": `<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="${OFFICE}/relationships" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>${blocks.join("")}${section}</w:body></w:document>`,
  };
  const packed = Object.fromEntries(Object.entries(files).map(([name, xml]) => [name, strToU8(`<?xml version="1.0" encoding="UTF-8" standalone="yes"?>${xml}`)]));
  const pictures = Object.fromEntries(media.map(({ name, bytes: content }) => [`word/media/${name}`, content]));
  return zipSync({ ...packed, ...pictures }).buffer as ArrayBuffer;
};
