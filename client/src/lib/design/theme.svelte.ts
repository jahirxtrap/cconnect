import { untrack } from "svelte";
import { devicePixelRatio } from "svelte/reactivity/window";
import { channelsOf, DEFAULT_ACCENT, DYNAMIC_ACCENT, THEME_ACCENT, withAlpha } from "./accents";
import { textOn } from "./contrast";
import { DEFAULT_FONTS } from "./fonts";
import { loadFace } from "./packs/faces";
import { packs } from "./packs/registry.svelte";
import { FONT_KINDS, THEME_KINDS, type FontKind, type ThemeKind } from "./packs/schema";
import { DEFAULT_TERMINAL, DEFAULT_THEMES } from "./themes";
import { isTauri } from "$lib/platform";
import { store } from "$lib/platform/storage";

export type ThemeMode = "system" | "light" | "dark";

export interface ThemePreview {
  kind: ThemeKind;
  theme: string;
  terminal: string;
}

const themeKey = (kind: ThemeKind) => `theme.${kind}`;

const fontKey = (kind: FontKind) => `theme.font_${kind}`;

const MODE_KEY = "theme.mode";

const ACCENT_KEY = "theme.accent_id";
const LENT_ACCENT_KEY = "theme.lent_accent";

const TERMINAL_KEY = "theme.terminal";

const LEGACY_FONT_KEYS: Partial<Record<FontKind, string>> = { emoji: "theme.font" };

const storedAccent = (): string => store.get<string | null>(ACCENT_KEY, null) ?? DEFAULT_ACCENT;

const storedFont = (kind: FontKind): string => {
  const legacy = LEGACY_FONT_KEYS[kind];
  return (
    store.get<string | null>(fontKey(kind), null) ??
    (legacy ? store.get<string | null>(legacy, null) : null) ??
    DEFAULT_FONTS[kind]
  );
};

const prefersDark = () => window.matchMedia("(prefers-color-scheme: dark)");

const TEXT_ZOOM_PROBE_PX = 100;

const textZoom = (): number => {
  const probe = document.createElement("span");
  probe.style.fontSize = `${TEXT_ZOOM_PROBE_PX}px`;
  document.body.append(probe);
  const zoom = parseFloat(getComputedStyle(probe).fontSize) / TEXT_ZOOM_PROBE_PX;
  probe.remove();
  return zoom || 1;
};

const ACCENT_ALPHAS = {
  selection: 0.32,
  quote: 0.6,
  soft: 0.14,
  ring: 0.4,
};

export const accentProperties = (color: string, colors: Readonly<Record<string, string>>): [string, string][] => [
  ["--c-accent", color],
  ["--c-on-accent", textOn(color, colors)],
  ...Object.entries(ACCENT_ALPHAS).map(([name, alpha]): [string, string] => [`--c-accent-${name}`, withAlpha(color, alpha)]),
];

export const ringVars = (color: string): string => `--c-accent-ring: ${withAlpha(color, ACCENT_ALPHAS.ring)};`;

interface AndroidSystemBars {
  setAppearance: (dark: boolean) => void;
  tintHandles: (red: number, green: number, blue: number) => void;
  accent: () => string;
}

const androidSystemBars = () => (window as unknown as { AndroidSystemBars?: AndroidSystemBars }).AndroidSystemBars;

const tintHandles = (accent: string) => {
  const channels = channelsOf(accent);
  if (channels) androidSystemBars()?.tintHandles(...channels);
};

const tintHandlesAt = ({ target }: PointerEvent) => {
  if (target instanceof Element) tintHandles(getComputedStyle(target).getPropertyValue("--c-accent"));
};

class Theme {
  readonly mode = $derived(store.get<ThemeMode>(MODE_KEY, "system"));
  readonly accentId = $derived(storedAccent());
  readonly fonts = $derived(Object.fromEntries(FONT_KINDS.map((kind) => [kind, storedFont(kind)])) as Record<FontKind, string>);
  readonly terminalId = $derived(store.get(TERMINAL_KEY, DEFAULT_TERMINAL));
  readonly themeIds = $derived(
    Object.fromEntries(THEME_KINDS.map((kind) => [kind, store.get(themeKey(kind), DEFAULT_THEMES[kind])])) as Record<
      ThemeKind,
      string
    >,
  );
  systemDark = $state(prefersDark().matches);
  systemAccent = $state<string | null>(null);
  preview = $state<ThemePreview | null>(null);
  painted = $state(0);
  environmentAccent = $state<string | null>(null);

  readonly dark = $derived(this.mode === "system" ? this.systemDark : this.mode === "dark");
  readonly modeKind = $derived<ThemeKind>(this.dark ? "dark" : "light");
  readonly kind = $derived<ThemeKind>(this.preview?.kind ?? this.modeKind);
  readonly current = $derived(packs.themeOf(this.kind, this.preview?.theme ?? this.themeIds[this.kind]));
  readonly terminal = $derived(packs.terminalOf(this.preview?.terminal ?? this.terminalId));
  readonly syntax = $derived(this.current.syntax);

  readonly appAccent = $derived(this.resolve(this.accentId));

  readonly accent = $derived(this.environmentAccent !== null ? this.resolve(this.environmentAccent) : this.appAccent);

  resolve(choice: string): string {
    if (choice === DYNAMIC_ACCENT) return this.systemAccent ?? this.current.accent;
    if (choice === THEME_ACCENT) return this.current.accent;
    return packs.accentOf(choice)?.color ?? this.current.accent;
  }

  lendAccent() {
    store.set(LENT_ACCENT_KEY, this.environmentAccent);
  }

  borrowAccent() {
    this.environmentAccent = store.get<string | null>(LENT_ACCENT_KEY, null);
  }

  accentVars(color: string): string {
    return accentProperties(color, this.current.colors)
      .map(([name, value]) => `${name}: ${value};`)
      .join("");
  }

  paint() {
    const root = document.documentElement;
    root.dataset.theme = this.kind;
    for (const [key, value] of Object.entries(this.current.colors)) root.style.setProperty(`--c-${key}`, value);
    for (const [key, value] of Object.entries(this.terminal.colors)) root.style.setProperty(`--c-terminal-${key}`, value);
    for (const [name, value] of accentProperties(this.accent, this.current.colors)) root.style.setProperty(name, value);
    for (const kind of FONT_KINDS) {
      const font = packs.fontOf(kind, this.fonts[kind]);
      void loadFace(font);
      root.style.setProperty(`--family-${kind}`, font.family);
    }
    androidSystemBars()?.setAppearance(this.kind === "dark");
    tintHandles(this.accent);
    untrack(() => this.painted++);
  }

  start() {
    prefersDark().addEventListener("change", (event) => (this.systemDark = event.matches));
    void this.#loadSystemAccent();
    if (androidSystemBars()) window.addEventListener("pointerdown", tintHandlesAt, { capture: true });
    const zoom = textZoom();
    $effect(() => {
      const scale = devicePixelRatio.current || 1;
      document.documentElement.style.setProperty("--px-grid", `${1 / scale}px`);
      document.documentElement.style.setProperty("--text-grid", `${1 / (scale * zoom)}px`);
    });
    $effect(() => this.paint());
  }

  setMode(mode: ThemeMode) {
    store.set(MODE_KEY, mode);
  }

  setTheme(kind: ThemeKind, id: string) {
    store.set(themeKey(kind), id);
  }

  setTerminal(id: string) {
    store.set(TERMINAL_KEY, id);
  }

  setAccent(choice: string) {
    store.set(ACCENT_KEY, choice);
  }

  setFont(kind: FontKind, id: string) {
    store.set(fontKey(kind), id);
  }

  async #loadSystemAccent() {
    const android = androidSystemBars();
    if (android) {
      this.systemAccent = android.accent() || null;
      return;
    }
    if (!isTauri) return;
    const { invoke } = await import("@tauri-apps/api/core");
    this.systemAccent = await invoke<string | null>("system_accent").catch(() => null);
  }
}

export const theme = new Theme();
