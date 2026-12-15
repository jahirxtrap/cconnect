import { untrack } from "svelte";
import { SvelteMap } from "svelte/reactivity";
import { isTauri, isTouch, systemName } from "./index";
import { store } from "./storage";

export type ShortcutScope =
  | "global"
  | "chat"
  | "terminal"
  | "shared"
  | "browser"
  | "project"
  | "databases"
  | "mods"
  | "preview";

export interface ShortcutDef {
  id: string;
  label: string;
  scope: ShortcutScope;
  keys: string;
  mac?: string;
  web?: string;
}

const CUSTOM_KEY = "shortcuts";

const APPLE = systemName() === "macos" || systemName() === "ios";

const NAMED_KEYS: Record<string, string> = {
  ArrowUp: "↑",
  ArrowDown: "↓",
  ArrowLeft: "←",
  ArrowRight: "→",
  Escape: "Esc",
  Delete: "Del",
  Backspace: APPLE ? "⌫" : "Backspace",
  Space: "Space",
  Equal: "+",
  Minus: "-",
};

const DIGIT_KEYS = Object.fromEntries(Array.from({ length: 10 }, (_, digit) => [String(digit), `Digit${digit}`]));

const LETTER_KEYS = Object.fromEntries(
  [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].flatMap((letter) => [
    [letter, `Key${letter}`],
    [letter.toLowerCase(), `Key${letter}`],
  ]),
);

const SYMBOL_KEYS: Record<string, string> = {
  ...DIGIT_KEYS,
  ...LETTER_KEYS,
  "+": "Equal",
  "=": "Equal",
  "-": "Minus",
};

export const SHORTCUTS: ShortcutDef[] = [
  { id: "tab.new", label: "SHORTCUT_TAB_NEW", scope: "chat", keys: "Mod+KeyT" },
  { id: "tab.close", label: "SHORTCUT_TAB_CLOSE", scope: "chat", keys: "Mod+KeyW" },
  { id: "tab.next", label: "SHORTCUT_TAB_NEXT", scope: "chat", keys: "Ctrl+Tab" },
  { id: "tab.previous", label: "SHORTCUT_TAB_PREVIOUS", scope: "chat", keys: "Ctrl+Shift+Tab" },
  { id: "tab.moveNext", label: "SHORTCUT_TAB_MOVE_NEXT", scope: "chat", keys: "Alt+ArrowRight" },
  { id: "tab.movePrevious", label: "SHORTCUT_TAB_MOVE_PREVIOUS", scope: "chat", keys: "Alt+ArrowLeft" },
  { id: "panel.left", label: "PANEL_LEFT", scope: "chat", keys: "Mod+KeyB" },
  { id: "panel.right", label: "PANEL_RIGHT", scope: "chat", keys: "" },
  { id: "panel.view", label: "VIEW_IN_CENTER", scope: "global", keys: "" },
  { id: "terminal.tab.new", label: "SHORTCUT_TERMINAL_TAB_NEW", scope: "terminal", keys: "Mod+KeyT" },
  { id: "terminal.tab.close", label: "SHORTCUT_TERMINAL_TAB_CLOSE", scope: "terminal", keys: "Mod+KeyW" },
  { id: "terminal.tab.next", label: "SHORTCUT_TERMINAL_TAB_NEXT", scope: "terminal", keys: "Ctrl+Tab" },
  { id: "terminal.tab.previous", label: "SHORTCUT_TERMINAL_TAB_PREVIOUS", scope: "terminal", keys: "Ctrl+Shift+Tab" },
  { id: "mods.tab.close", label: "SHORTCUT_MODS_TAB_CLOSE", scope: "mods", keys: "Mod+KeyW" },
  { id: "mods.tab.next", label: "SHORTCUT_MODS_TAB_NEXT", scope: "mods", keys: "Ctrl+Tab" },
  { id: "mods.tab.previous", label: "SHORTCUT_MODS_TAB_PREVIOUS", scope: "mods", keys: "Ctrl+Shift+Tab" },
  { id: "mods.band.focus", label: "SHORTCUT_MODS_BAND_FOCUS", scope: "chat", keys: "Alt+ArrowUp" },
  { id: "mods.band.toggle", label: "SHORTCUT_MODS_BAND_TOGGLE", scope: "chat", keys: "" },
  { id: "terminal.copy", label: "SHORTCUT_TERMINAL_COPY", scope: "terminal", keys: "Mod+KeyC" },
  { id: "terminal.paste", label: "SHORTCUT_TERMINAL_PASTE", scope: "terminal", keys: "Mod+KeyV" },
  { id: "terminal.find", label: "SHORTCUT_TERMINAL_FIND", scope: "terminal", keys: "Ctrl+Shift+KeyF", mac: "Meta+KeyF" },
  { id: "browser.tab.new", label: "SHORTCUT_BROWSER_TAB_NEW", scope: "browser", keys: "Mod+KeyT" },
  { id: "browser.tab.close", label: "SHORTCUT_BROWSER_TAB_CLOSE", scope: "browser", keys: "Mod+KeyW" },
  { id: "browser.tab.next", label: "SHORTCUT_BROWSER_TAB_NEXT", scope: "browser", keys: "Ctrl+Tab" },
  {
    id: "browser.tab.previous",
    label: "SHORTCUT_BROWSER_TAB_PREVIOUS",
    scope: "browser",
    keys: "Ctrl+Shift+Tab",
  },
  { id: "browser.reload", label: "SHORTCUT_BROWSER_RELOAD", scope: "browser", keys: "Mod+KeyR", web: "" },
  { id: "browser.back", label: "SHORTCUT_BROWSER_BACK", scope: "browser", keys: "Alt+ArrowLeft" },
  { id: "browser.forward", label: "SHORTCUT_BROWSER_FORWARD", scope: "browser", keys: "Alt+ArrowRight" },
  { id: "browser.address", label: "SHORTCUT_BROWSER_ADDRESS", scope: "browser", keys: "Mod+KeyL" },
  { id: "browser.zoom.in", label: "SHORTCUT_BROWSER_ZOOM_IN", scope: "browser", keys: "Mod+Equal" },
  { id: "browser.zoom.out", label: "SHORTCUT_BROWSER_ZOOM_OUT", scope: "browser", keys: "Mod+Minus" },
  { id: "browser.zoom.reset", label: "SHORTCUT_BROWSER_ZOOM_RESET", scope: "browser", keys: "Mod+Digit0" },
  { id: "preview.zoom.in", label: "SHORTCUT_BROWSER_ZOOM_IN", scope: "preview", keys: "Mod+Equal" },
  { id: "preview.zoom.out", label: "SHORTCUT_BROWSER_ZOOM_OUT", scope: "preview", keys: "Mod+Minus" },
  { id: "preview.zoom.reset", label: "SHORTCUT_BROWSER_ZOOM_RESET", scope: "preview", keys: "Mod+Digit0" },
  { id: "browser.pick", label: "SHORTCUT_BROWSER_PICK", scope: "browser", keys: "Mod+Shift+KeyE" },
  { id: "browser.copy", label: "SHORTCUT_BROWSER_COPY", scope: "browser", keys: "Mod+KeyC" },
  { id: "browser.cut", label: "SHORTCUT_BROWSER_CUT", scope: "browser", keys: "Mod+KeyX" },
  { id: "browser.paste", label: "SHORTCUT_BROWSER_PASTE", scope: "browser", keys: "Mod+KeyV" },
  { id: "project.changes", label: "SHORTCUT_PROJECT_CHANGES", scope: "project", keys: "Mod+KeyG" },
  { id: "project.commit", label: "SHORTCUT_PROJECT_COMMIT", scope: "project", keys: "Mod+KeyJ" },
  { id: "project.selectAll", label: "SHORTCUT_PROJECT_SELECT_ALL", scope: "project", keys: "Mod+KeyA" },
  { id: "databases.run", label: "RUN", scope: "databases", keys: "Mod+Enter" },
  { id: "shared.selectAll", label: "SHORTCUT_SHARED_SELECT_ALL", scope: "shared", keys: "Mod+KeyA" },
  { id: "shared.copy", label: "SHORTCUT_SHARED_COPY", scope: "shared", keys: "Mod+KeyC" },
  { id: "shared.cut", label: "SHORTCUT_SHARED_CUT", scope: "shared", keys: "Mod+KeyX" },
  { id: "shared.paste", label: "SHORTCUT_SHARED_PASTE", scope: "shared", keys: "Mod+KeyV" },
  { id: "shared.delete", label: "SHORTCUT_SHARED_DELETE", scope: "shared", keys: "Delete", mac: "Meta+Backspace" },
  { id: "view.tab.next", label: "SHORTCUT_VIEW_TAB_NEXT", scope: "global", keys: "Ctrl+Tab" },
  { id: "view.tab.previous", label: "SHORTCUT_VIEW_TAB_PREVIOUS", scope: "global", keys: "Ctrl+Shift+Tab" },
  {
    id: "window.fullscreen",
    label: "SHORTCUT_WINDOW_FULLSCREEN",
    scope: "global",
    keys: "F11",
    mac: "Ctrl+Meta+KeyF",
    web: "",
  },
  { id: "window.refresh", label: "REFRESH", scope: "global", keys: "Mod+KeyR", web: "" },
  { id: "window.find", label: "SHORTCUT_WINDOW_FIND", scope: "global", keys: "Mod+KeyF", web: "" },
  { id: "window.commands", label: "COMMANDS", scope: "global", keys: "Mod+KeyK" },
];

const BY_ID = new Map(SHORTCUTS.map((shortcut) => [shortcut.id, shortcut]));

export type ShortcutKeys = Record<string, string>;

const MOD = APPLE ? "Meta" : "Ctrl";
const MODIFIER_ORDER = ["Ctrl", "Alt", "Shift", "Meta"];

const normalize = (keys: string): string => {
  if (!keys) return "";
  const parts = keys.split("+");
  const code = parts.pop() ?? "";
  const held = parts.map((part) => (part === "Mod" ? MOD : part));
  return [...MODIFIER_ORDER.filter((modifier) => held.includes(modifier)), code].join("+");
};

export const defaultKeys = (id: string): string => {
  const shortcut = BY_ID.get(id);
  if (!shortcut) return "";
  if (!isTauri && shortcut.web !== undefined) return normalize(shortcut.web);
  if (APPLE && shortcut.mac !== undefined) return normalize(shortcut.mac);
  return normalize(shortcut.keys);
};

export const keysIn = (id: string, custom: ShortcutKeys): string =>
  custom[id] === undefined ? defaultKeys(id) : normalize(custom[id]);

export const keyCodeOf = (event: KeyboardEvent): string => SYMBOL_KEYS[event.key] ?? event.code;

export const signature = (event: KeyboardEvent): string =>
  [
    ...(event.ctrlKey ? ["Ctrl"] : []),
    ...(event.altKey ? ["Alt"] : []),
    ...(event.shiftKey ? ["Shift"] : []),
    ...(event.metaKey ? ["Meta"] : []),
    keyCodeOf(event),
  ].join("+");

const keyLabel = (code: string): string => {
  if (NAMED_KEYS[code]) return NAMED_KEYS[code];
  if (code.startsWith("Key")) return code.slice(3);
  if (code.startsWith("Digit")) return code.slice(5);
  if (code.startsWith("Numpad")) return code.slice(6);
  return code;
};

const THIN_SPACE = " ";

const META_LABEL = systemName() === "linux" ? "Super" : "Win";

const MODIFIER_LABELS: Record<string, string> = APPLE
  ? { Ctrl: "⌃", Alt: "⌥", Shift: "⇧", Meta: "⌘" }
  : { Ctrl: "Ctrl", Alt: "Alt", Shift: "⇧", Meta: META_LABEL };

export const describe = (keys: string): string => {
  const parts = keys.split("+");
  const code = parts.pop() ?? "";
  return [...parts.map((part) => MODIFIER_LABELS[part] ?? part), keyLabel(code)].join(THIN_SPACE);
};

const ariaKey = (code: string): string => {
  if (code.startsWith("Key")) return code.slice(3);
  if (code.startsWith("Digit")) return code.slice(5);
  if (code.startsWith("Numpad")) return code.slice(6);
  return code;
};

const ariaKeys = (keys: string): string => {
  const parts = keys.split("+");
  const code = parts.pop() ?? "";
  return [...parts.map((part) => (part === "Ctrl" ? "Control" : part)), ariaKey(code)].join("+");
};

type Handler = () => boolean | void;

class Shortcuts {
  readonly #custom = $derived(store.get<ShortcutKeys>(CUSTOM_KEY, {}));
  #handlers = new SvelteMap<string, Handler[]>();

  get custom() {
    return this.#custom;
  }

  register(id: string, handler: Handler): () => void {
    const claimed = untrack(() => this.#handlers.get(id)) ?? [];
    claimed.push(handler);
    this.#handlers.set(id, claimed);
    return () => {
      const current = untrack(() => this.#handlers.get(id));
      if (!current) return;
      const index = current.lastIndexOf(handler);
      if (index >= 0) current.splice(index, 1);
      if (!current.length) this.#handlers.delete(id);
    };
  }

  handle(event: KeyboardEvent, scopes: ShortcutScope[]): boolean {
    return this.dispatch(signature(event), scopes);
  }

  dispatch(keys: string, scopes: ShortcutScope[]): boolean {
    return scopes.some((scope) => {
      const match = SHORTCUTS.find((shortcut) => shortcut.scope === scope && this.keys(shortcut.id) === keys);
      return match !== undefined && this.run(match.id);
    });
  }

  run(id: string | null): boolean {
    const handler = id ? this.#handlers.get(id)?.at(-1) : null;
    return handler ? handler() !== false : false;
  }

  available(scopes: ShortcutScope[]): ShortcutDef[] {
    return SHORTCUTS.filter(
      (shortcut) => scopes.includes(shortcut.scope) && this.#handlers.has(shortcut.id),
    );
  }

  keys(id: string): string {
    return keysIn(id, this.#custom);
  }

  hint(id: string): string {
    if (isTouch) return "";
    const keys = this.keys(id);
    return keys ? describe(keys) : "";
  }

  aria(id: string): string | undefined {
    const keys = this.keys(id);
    return keys ? ariaKeys(keys) : undefined;
  }

  idFor(keys: string, scopes: ShortcutScope[]): string | null {
    for (const scope of scopes) {
      const match = SHORTCUTS.find(
        (shortcut) => shortcut.scope === scope && this.keys(shortcut.id) === keys,
      );
      if (match) return match.id;
    }
    return null;
  }

  set(id: string, keys: string) {
    this.replace({ ...this.#custom, [id]: keys });
  }

  replace(custom: ShortcutKeys) {
    store.set(CUSTOM_KEY, custom);
  }
}

export const conflicts = (id: string, keys: string, custom: ShortcutKeys): ShortcutDef[] => {
  const scope = BY_ID.get(id)?.scope;
  return SHORTCUTS.filter(
    (shortcut) =>
      shortcut.id !== id &&
      keysIn(shortcut.id, custom) === keys &&
      (shortcut.scope === scope || shortcut.scope === "global" || scope === "global"),
  );
};

export const shortcuts = new Shortcuts();
