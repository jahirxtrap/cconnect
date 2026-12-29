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

/** A script of theirs whose imports by package name point at the files served beside it. */
const linked = (path: string, paths: Record<string, string>): string =>
  scriptOf(path).replace(NAMED_IMPORT, (found, name: string) =>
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
  resolveId: (id) => (id === FONTS_MODULE ? `${RESOLVED}${id}` : null),
  load: (id) => (id === `${RESOLVED}${FONTS_MODULE}` ? fonts(carried) : null),
  transform(code, id) {
    if (!carried || !id.replaceAll("\\", "/").includes(SOURCES) || !code.match(LIBRARY_IMPORT)) return null;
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
