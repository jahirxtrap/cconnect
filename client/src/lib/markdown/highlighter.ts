import { bundledLanguages } from "shiki/langs";
import type { GrammarState, HighlighterCore, RegexEngine, ThemeRegistrationAny } from "shiki/core";
import { extensionOf, fileNameOf } from "$lib/data/paths";
import { packs } from "$lib/design/packs/registry.svelte";
import { Kept } from "./kept";

interface Highlighter {
  instance: HighlighterCore;
  toHtml: (typeof import("shiki/core"))["hastToHtml"];
  compile: (patterns: string[]) => void;
}

interface Batch {
  text: string;
  html: string;
  after: GrammarState | undefined;
}

export interface Colored {
  code: string;
  lang: string;
  theme: string;
  html: string[];
}

export const VISIBLE_LINES = 80;
const BATCH_LINES = 16;
const SLICE_MS = 8;
const LONG_BATCH = 20_000;
const LINE_BREAK = /<br\s*\/?>/;

const ALIASES: Record<string, string> = {
  bashrc: "bash",
  cmd: "bat",
  conf: "ini",
  csproj: "xml",
  cxx: "cpp",
  dockerignore: "properties",
  editorconfig: "ini",
  ejs: "html",
  env: "dotenv",
  geojson: "json",
  gitattributes: "properties",
  gitconfig: "ini",
  gitignore: "properties",
  gradle: "groovy",
  h: "c",
  hh: "cpp",
  hpp: "cpp",
  htm: "html",
  ipynb: "json",
  kml: "xml",
  m: "objective-c",
  make: "makefile",
  mk: "makefile",
  npmrc: "ini",
  plist: "xml",
  pyi: "python",
  tex: "latex",
  webmanifest: "json",
  xsd: "xml",
};

const LANGUAGE_BY_NAME: Record<string, string> = {
  caddyfile: "nginx",
  "cargo.lock": "toml",
  "cmakelists.txt": "cmake",
  containerfile: "docker",
  dockerfile: "docker",
  gemfile: "ruby",
  gnumakefile: "makefile",
  jenkinsfile: "groovy",
  justfile: "just",
  makefile: "makefile",
  "nginx.conf": "nginx",
  podfile: "ruby",
  procfile: "yaml",
  rakefile: "ruby",
  vagrantfile: "ruby",
};

let pending: Promise<Highlighter> | null = null;
const loaded = new Set<string>();
const themes = new Map<string, Promise<void>>();

const forgetting = <T>(load: Promise<T>, forget: () => void): Promise<T> => {
  load.catch(forget);
  return load;
};

let sliceEnd = 0;

const startSlice = () => (sliceEnd = performance.now() + SLICE_MS);

const sliceOver = () => performance.now() >= sliceEnd;

const nextSlice = async () => {
  await (globalThis.scheduler?.postTask(() => undefined) ?? new Promise<void>((resolve) => setTimeout(resolve)));
  startSlice();
};

class Uncompiled {
  constructor(readonly patterns: string[]) {}
}

const highlighter = () => {
  pending ??= forgetting(
    (async () => {
      const [{ createHighlighterCore, hastToHtml }, { createJavaScriptRegexEngine }] = await Promise.all([
        import("shiki/core"),
        import("shiki/engine/javascript"),
      ]);
      const compiled = new Map<string, RegExp | Error>();
      const whole = createJavaScriptRegexEngine({ cache: compiled });
      const compile = (patterns: string[]) => {
        while (patterns.length && !sliceOver()) whole.createScanner([patterns.pop() as string]);
      };
      const engine: RegexEngine = {
        ...whole,
        createScanner: (patterns) => {
          const fresh = patterns.filter((pattern) => typeof pattern === "string" && !compiled.has(pattern)) as string[];
          compile(fresh);
          if (fresh.length) throw new Uncompiled(fresh);
          return whole.createScanner(patterns);
        },
      };
      const instance = await createHighlighterCore({ themes: [], langs: [], engine });
      return { instance, toHtml: hastToHtml, compile };
    })(),
    () => (pending = null),
  );
  return pending;
};

const registration = async (syntax: string): Promise<ThemeRegistrationAny> => {
  const source = (await packs.loadSyntax(syntax)) as { default?: ThemeRegistrationAny } & ThemeRegistrationAny;
  return { ...(source.default ?? source), name: syntax };
};

const themeLoaded = (instance: HighlighterCore, syntax: string) => {
  let load = themes.get(syntax);
  if (!load) {
    load = forgetting(
      registration(syntax).then((theme) => instance.loadTheme(theme)),
      () => themes.delete(syntax),
    );
    themes.set(syntax, load);
  }
  return load;
};

const kept = new Kept<string[]>();

const inkOf = (lang: string, theme: string) => `${theme}\n${lang}\n`;

export const coloredBefore = (code: string, lang: string, theme: string): string[] | null =>
  kept.get(inkOf(lang, theme) + code);

export const keepColored = ({ code, lang, theme, html }: Colored) => kept.set(inkOf(lang, theme) + code, html);

export const forgetSyntax = (ids: readonly string[]) => {
  for (const id of ids) {
    themes.delete(id);
    kept.forget(`${id}\n`);
  }
};

export const resolveLang = (lang: string | null | undefined): string | null => {
  if (!lang) return null;
  const normalized = lang.toLowerCase().trim();
  const resolved = ALIASES[normalized] ?? normalized;
  return resolved in bundledLanguages ? resolved : null;
};

/** The language a file is written in, by its whole name when that says more than its extension. */
export const languageOf = (filename: string): string | null =>
  resolveLang(LANGUAGE_BY_NAME[fileNameOf(filename).toLowerCase()] ?? extensionOf(filename));

const prepared = async (lang: string, theme: string): Promise<Highlighter> => {
  const ready = await highlighter();
  await themeLoaded(ready.instance, theme);
  if (!loaded.has(lang)) {
    const grammar = await bundledLanguages[lang as keyof typeof bundledLanguages]();
    await ready.instance.loadLanguage(grammar as Parameters<HighlighterCore["loadLanguage"]>[0]);
    loaded.add(lang);
  }
  return ready;
};

const paintBatch = async (
  { instance, toHtml, compile }: Highlighter,
  text: string,
  lang: string,
  theme: string,
  before: GrammarState | undefined,
): Promise<Batch> => {
  const limit = text.length > LONG_BATCH ? undefined : 0;
  for (;;) {
    try {
      const root = instance.codeToHast(text, { lang, theme, structure: "inline", grammarState: before, tokenizeTimeLimit: limit });
      return { text, html: toHtml(root), after: instance.getLastGrammarState(root) };
    } catch (reason) {
      if (!(reason instanceof Uncompiled)) throw reason;
      while (reason.patterns.length) {
        await nextSlice();
        compile(reason.patterns);
      }
    }
  }
};

export async function* highlightSlices(
  code: string,
  lang: string,
  theme: string,
  firstLines = VISIBLE_LINES,
): AsyncGenerator<string[]> {
  const ready = await prepared(lang, theme);
  const lines = code.split(/\r?\n/);
  let state: GrammarState | undefined;
  let at = 0;
  let least = firstLines;
  startSlice();
  while (at < lines.length) {
    const slice: string[] = [];
    while (at < lines.length && (slice.length < least || !sliceOver())) {
      const batch = lines.slice(at, at + BATCH_LINES);
      const { html, after } = await paintBatch(ready, batch.join("\n"), lang, theme, state);
      state = after;
      slice.push(...html.split(LINE_BREAK));
      at += batch.length;
    }
    yield slice;
    least = 0;
    if (at < lines.length) await nextSlice();
  }
}

export const highlightLines = async (code: string, lang: string, theme: string): Promise<string[]> => {
  const lines: string[] = [];
  for await (const slice of highlightSlices(code, lang, theme)) lines.push(...slice);
  return lines;
};

export class GrowingCode {
  #ink = "";
  #batches: Batch[] = [];

  async paint(code: string, lang: string, theme: string, wanted: () => boolean): Promise<Colored | null> {
    const ready = await prepared(lang, theme);
    if (!wanted()) return null;
    const ink = inkOf(lang, theme);
    if (ink !== this.#ink) this.#batches = [];
    this.#ink = ink;
    const lines = code.split(/\r?\n/);
    const count = Math.ceil(lines.length / BATCH_LINES);
    startSlice();
    for (let index = 0; index < count; index++) {
      const text = lines.slice(index * BATCH_LINES, (index + 1) * BATCH_LINES).join("\n");
      if (this.#batches[index]?.text === text) continue;
      if (sliceOver()) await nextSlice();
      if (!wanted()) return null;
      const batch = await paintBatch(ready, text, lang, theme, this.#batches[index - 1]?.after);
      if (!wanted()) return null;
      this.#batches.length = index;
      this.#batches.push(batch);
    }
    this.#batches.length = count;
    return { code, lang, theme, html: this.#batches.map(({ html }) => html) };
  }
}
