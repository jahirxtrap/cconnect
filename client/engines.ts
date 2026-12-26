import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, posix } from "node:path";
import { fileURLToPath } from "node:url";
import type { Plugin } from "vite";

interface Library {
  files: RegExp;
  entry?: string;
}

const MODULES = join(dirname(fileURLToPath(import.meta.url)), "node_modules");
const LOADER = "/src/lib/services/engines.ts";
const SOURCES = "/src/lib/";
const FOLDER = "engines";
const FONTS_MODULE = "virtual:office-fonts";
const RESOLVED = "\0";
const OFFICE = "@silurus/ooxml";
const OFFICE_LIBRARIES = [OFFICE, `${OFFICE}-legacy-office`, `${OFFICE}-opendocument`];
const OFFICE_CODE = /^dist\/(?!node\.)(?:assets\/)?[^/]+\.(?:m?js|wasm)$/;
const DRAWING_WORKER = /\/assets\/render-worker-/;
const DRAWN_APART = "DOCX";
const OWN_CANVAS = { from: "this.free.push(t)", to: "t.canvas.width=0" };
const PAGES_AHEAD = { from: ".options().overscan??1", to: ".options().ahead?.()??1" };
const KEPT_PIXELS = 32_000_000;
const KEPT_PAGES = {
  from: "let r=this.unitsIn(n);for(let[e,t]of[...this.slots])r.has(e)||this.recycleSlot(e,t);",
  to:
    "let far=e=>Math.abs(e-n.topIndex),nearest=(e,t)=>far(e)-far(t),room=" +
    `${KEPT_PIXELS},r=new Set([...this.unitsIn(n)].sort(nearest));` +
    "for(let[e,s]of[...this.slots].sort(([e],[t])=>nearest(e,t))){" +
    "room-=s.canvas.width*s.canvas.height;if(r.has(e))continue;" +
    "room>0&&this.hooks.renderedScale(s)>0&&e<this.hooks.count()?t&&this.hooks.positionSlot(e,s,n):this.recycleSlot(e,s)}",
};
const WANTED_PAGES = {
  from: 'J(this._doc,t,e,"worker",{width:n',
  to: 'J(this._doc,t,e,"worker",{wanted:()=>this._slots.get(e)?.canvas===t,width:n',
};
const ZOOM_POINT = [
  { from: "setScale(e){this._zoom.setScale(e)}", to: "setScale(e,t){this._zoom.pendingAnchor=t??null,this._zoom.setScale(e)}" },
  { from: "setScale(e){this.assertOpen(),this.engine.setScale(e),", to: "setScale(e,t){this.assertOpen(),this.engine.setScale(e,t)," },
  { from: "setScale(e){let t=this.opts.zoomMin??.1,", to: "setScale(e,at){at&&(this._pendingZoomAnchor=at);let t=this.opts.zoomMin??.1," },
];
const FIRST_PAGE_SCALE = {
  from: "let t=this._widestPageWidthPt();return t<=0",
  to: "let t=this._doc.pageSize(0).widthPt;return t<=0",
};
const VIEWER_CHANGES = [OWN_CANVAS, PAGES_AHEAD, KEPT_PAGES, WANTED_PAGES, FIRST_PAGE_SCALE, ...ZOOM_POINT];
const OFFICE_FONT = /^files\/[a-z]+-(?:latin|latin-ext|cyrillic|greek)-(?:400|700)-(?:normal|italic)\.woff2$/;
const SCRIPT = /\.m?js$/;
const NAMED_IMPORT = /\bfrom\s*"([^"./][^"]*)"/g;

const LIBRARIES: Record<string, Library> = {
  ...Object.fromEntries(OFFICE_LIBRARIES.map((name) => [name, { files: OFFICE_CODE }])),
  mermaid: { files: /^dist\/(?:mermaid\.esm\.min|chunks\/[^/]+)\.mjs$/, entry: "dist/mermaid.esm.min.mjs" },
};

const FONTS = ["arimo", "caladea", "carlito", "cousine", "tinos"].map((family) => `@fontsource/${family}`);

export const ENGINE_LIBRARIES = [...Object.keys(LIBRARIES), ...FONTS];

const LIBRARY_IMPORT = new RegExp(`\\bimport\\(\\s*["'\`]((?:${Object.keys(LIBRARIES).join("|")})(?:/[\\w-]+)?)["'\`]\\s*\\)`, "g");

const filesOf = (name: string, pattern: RegExp): string[] =>
  readdirSync(join(MODULES, name), { recursive: true, encoding: "utf8" })
    .map((path) => path.replaceAll("\\", "/"))
    .filter((path) => pattern.test(path));

const importPaths = (): Record<string, string> =>
  Object.fromEntries(
    Object.entries(LIBRARIES).flatMap(([name, { entry }]) => {
      if (entry) return [[name, `${name}/${entry}`]];
      const manifest = JSON.parse(readFileSync(join(MODULES, name, "package.json"), "utf8"));
      const exported = Object.entries(manifest.exports as Record<string, { import: string }>);
      return exported.map(([subpath, { import: file }]) => [posix.join(name, subpath), posix.join(name, file)]);
    }),
  );

const scriptOf = (path: string): string => readFileSync(join(MODULES, path), "utf8");

/** Whether a file of theirs is ever run: a worker draws the documents, never the slides or sheets. */
const runs = (path: string): boolean => !DRAWING_WORKER.test(path) || scriptOf(path).includes(DRAWN_APART);

const changed = (code: string): string => VIEWER_CHANGES.reduce((script, { from, to }) => script.replace(from, to), code);

const checkViewer = () => {
  const scripts = filesOf(OFFICE, OFFICE_CODE).filter((path) => SCRIPT.test(path)).map((path) => scriptOf(`${OFFICE}/${path}`));
  const missing = VIEWER_CHANGES.find(({ from }) => !scripts.some((script) => script.includes(from)));
  if (missing) throw new Error(`${OFFICE} no longer has ${missing.from}`);
};

/** A script of theirs whose imports by package name point at the files served beside it. */
const linked = (path: string, paths: Record<string, string>): string =>
  changed(scriptOf(path)).replace(NAMED_IMPORT, (found, name: string) =>
    paths[name] ? `from "./${posix.relative(posix.dirname(path), paths[name])}"` : found,
  );

const fontFiles = () => FONTS.flatMap((name) => filesOf(name, OFFICE_FONT).map((path) => ({ name, path })));

const fonts = (carried: boolean): string => {
  const found = fontFiles();
  if (carried) return `export default ${JSON.stringify(Object.fromEntries(found.map(({ name, path }) => [path, `engine:${name}/${path}`])))};`;
  const imports = found.map(({ name, path }, index) => `import font${index} from "${name}/${path}?url&no-inline";`);
  return `${imports.join("\n")}\nexport default { ${found.map(({ path }, index) => `"${path}": font${index}`).join(", ")} };`;
};

/** Carries the heavy libraries in the apps as the files they are, beside the bundled ones. */
export const engines = (carried: boolean): Plugin => ({
  name: "engines",
  config: () => ({ optimizeDeps: { exclude: OFFICE_LIBRARIES } }),
  buildStart: checkViewer,
  resolveId: (id) => (id === FONTS_MODULE ? `${RESOLVED}${id}` : null),
  load: (id) => (id === `${RESOLVED}${FONTS_MODULE}` ? fonts(carried) : null),
  transform(code, id) {
    const path = id.replaceAll("\\", "/");
    if (path.includes(`/${OFFICE}/`)) return { code: changed(code), map: null };
    if (!carried || !path.includes(SOURCES) || !code.match(LIBRARY_IMPORT)) return null;
    const paths = importPaths();
    const loaded = code.replace(LIBRARY_IMPORT, (_found, name: string) => {
      if (!paths[name]) throw new Error(`${name} has no file to load`);
      return `loadCarriedEngine("engine:${paths[name]}")`;
    });
    return { code: `import { loadEngine as loadCarriedEngine } from "${LOADER}";\n${loaded}`, map: null };
  },
  generateBundle() {
    if (!carried) return;
    const paths = importPaths();
    const code = Object.entries(LIBRARIES).flatMap(([name, { files }]) => filesOf(name, files).map((path) => `${name}/${path}`));
    for (const path of [...code.filter(runs), ...fontFiles().map(({ name, path }) => `${name}/${path}`)]) {
      const source = SCRIPT.test(path) ? linked(path, paths) : readFileSync(join(MODULES, path));
      this.emitFile({ type: "asset", fileName: `${FOLDER}/${path}`, source });
    }
  },
});
