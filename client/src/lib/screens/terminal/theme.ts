import type { ISearchOptions } from "@xterm/addon-search";
import type { ITheme } from "@xterm/xterm";
import { blend } from "$lib/design/accents";
import { isLight, TEXT_CONTRAST } from "$lib/design/contrast";

export const FONT_SIZE = 13;
export const LINE_HEIGHT = 1;

const NO_CONTRAST = 1;
const MATCH_ALPHA = 0.45;
const ACTIVE_MATCH_ALPHA = 0.8;
const FONT_WEIGHTS = ["", "bold "];

const token = (name: string, element: Element = document.documentElement) =>
  getComputedStyle(element).getPropertyValue(name).trim();

const ansi = (name: string) => token(`--c-terminal-${name}`);

export const terminalFont = (): string => token("--font-terminal");

export const fontReady = (family: string): Promise<unknown> =>
  Promise.all(FONT_WEIGHTS.map((weight) => document.fonts.load(`${weight}${FONT_SIZE}px ${family}`))).catch(() => null);

export const searchDecorations = (element: Element): ISearchOptions["decorations"] => {
  const accent = token("--c-accent", element);
  const ground = ansi("background");
  return {
    matchBackground: blend(accent, ground, MATCH_ALPHA),
    matchOverviewRuler: accent,
    activeMatchBackground: blend(accent, ground, ACTIVE_MATCH_ALPHA),
    activeMatchBorder: ansi("foreground"),
    activeMatchColorOverviewRuler: accent,
  };
};

export const terminalContrast = (): number => (isLight(ansi("background")) ? TEXT_CONTRAST : NO_CONTRAST);

export const terminalTheme = (): ITheme => ({
  background: ansi("background"),
  foreground: ansi("foreground"),
  cursor: ansi("foreground"),
  cursorAccent: ansi("background"),
  selectionBackground: token("--c-accent-selection"),
  black: ansi("black"),
  red: ansi("red"),
  green: ansi("green"),
  yellow: ansi("yellow"),
  blue: ansi("blue"),
  magenta: ansi("magenta"),
  cyan: ansi("cyan"),
  white: ansi("white"),
  brightBlack: ansi("bright-black"),
  brightRed: ansi("bright-red"),
  brightGreen: ansi("bright-green"),
  brightYellow: ansi("bright-yellow"),
  brightBlue: ansi("bright-blue"),
  brightMagenta: ansi("bright-magenta"),
  brightCyan: ansi("bright-cyan"),
  brightWhite: ansi("bright-white"),
});
