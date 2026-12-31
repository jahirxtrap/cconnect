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

export type ShortcutGroup = ShortcutScope | "tabs";

export interface ShortcutDef {
  id: string;
  label: string;
  scope: ShortcutScope | ShortcutScope[];
  group?: ShortcutGroup;
  keys: string;
  mac?: string;
  web?: string;
}

export const MAIN_BUTTON = 0;
export const MIDDLE_BUTTON = 1;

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
  Digit: "1–9",
};

const ANY_DIGIT = "Digit";
const ONE_DIGIT = /Digit([1-9])$/;
const DIGITS = [1, 2, 3, 4, 5, 6, 7, 8, 9];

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

const TABBED: ShortcutScope[] = ["chat", "terminal", "browser", "mods"];

export const SHORTCUTS: ShortcutDef[] = [
  { id: "tab.new", label: "NEW_TAB", group: "tabs", scope: ["chat", "terminal", "browser"], keys: "Mod+KeyT" },
  { id: "tab.close", label: "CLOSE_TAB", group: "tabs", scope: TABBED, keys: "Mod+KeyW" },
  { id: "tab.next", label: "SHORTCUT_TAB_NEXT", group: "tabs", scope: [...TABBED, "global"], keys: "Ctrl+Tab" },
  {
    id: "tab.previous",
    label: "SHORTCUT_TAB_PREVIOUS",
    group: "tabs",
    scope: [...TABBED, "global"],
    keys: "Ctrl+Shift+Tab",
  },
  { id: "tab.pick", label: "SHORTCUT_TAB_PICK", group: "tabs", scope: TABBED, keys: "Mod+Digit" },
  { id: "tab.moveNext", label: "SHORTCUT_TAB_MOVE_NEXT", group: "tabs", scope: "chat", keys: "Alt+ArrowRight" },
  { id: "tab.movePrevious", label: "SHORTCUT_TAB_MOVE_PREVIOUS", group: "tabs", scope: "chat", keys: "Alt+ArrowLeft" },
  { id: "panel.left", label: "PANEL_LEFT", scope: "chat", keys: "Mod+KeyB" },
  { id: "panel.right", label: "PANEL_RIGHT", scope: "chat", keys: "" },
  { id: "mods.band.focus", label: "SHORTCUT_MODS_BAND_FOCUS", scope: "chat", keys: "Alt+ArrowUp" },
  { id: "mods.band.toggle", label: "SHORTCUT_MODS_BAND_TOGGLE", scope: "chat", keys: "" },
  { id: "terminal.find", label: "SHORTCUT_TERMINAL_FIND", scope: "terminal", keys: "Ctrl+Shift+KeyF", mac: "Meta+KeyF" },
  { id: "browser.back", label: "SHORTCUT_BROWSER_BACK", scope: "browser", keys: "Alt+ArrowLeft" },
  { id: "browser.forward", label: "SHORTCUT_BROWSER_FORWARD", scope: "browser", keys: "Alt+ArrowRight" },
  { id: "browser.address", label: "SHORTCUT_BROWSER_ADDRESS", scope: "browser", keys: "Mod+KeyL" },
  { id: "browser.pick", label: "SHORTCUT_BROWSER_PICK", scope: "browser", keys: "Mod+Shift+KeyE" },
  { id: "project.changes", label: "SHORTCUT_PROJECT_CHANGES", scope: "project", keys: "Mod+KeyG" },
  { id: "project.commit", label: "SHORTCUT_PROJECT_COMMIT", scope: "project", keys: "Mod+KeyJ" },
  { id: "databases.run", label: "RUN", scope: "databases", keys: "Mod+Enter" },
  { id: "shared.delete", label: "SHORTCUT_SHARED_DELETE", scope: "shared", keys: "Delete", mac: "Meta+Backspace" },
  { id: "edit.copy", label: "COPY", scope: ["terminal", "browser", "shared"], keys: "Mod+KeyC" },
  { id: "edit.cut", label: "CUT", scope: ["browser", "shared"], keys: "Mod+KeyX" },
  { id: "edit.paste", label: "PASTE", scope: ["terminal", "browser", "shared"], keys: "Mod+KeyV" },
  { id: "edit.selectAll", label: "SELECT_ALL", scope: ["shared", "project"], keys: "Mod+KeyA" },
  { id: "zoom.in", label: "SHORTCUT_BROWSER_ZOOM_IN", scope: ["browser", "preview"], keys: "Mod+Equal" },
  { id: "zoom.out", label: "SHORTCUT_BROWSER_ZOOM_OUT", scope: ["browser", "preview"], keys: "Mod+Minus" },
  { id: "zoom.reset", label: "SHORTCUT_BROWSER_ZOOM_RESET", scope: ["browser", "preview"], keys: "Mod+Digit0" },
  { id: "window.refresh", label: "REFRESH", scope: ["global", "browser"], keys: "Mod+KeyR", web: "" },
  { id: "viewer.move", label: "VIEWER_MOVE", scope: "global", keys: "" },
  {
    id: "window.fullscreen",
    label: "FULL_SCREEN",
    scope: "global",
    keys: "F11",
    mac: "Ctrl+Meta+KeyF",
    web: "",
  },
  { id: "window.find", label: "SHORTCUT_WINDOW_FIND", scope: ["global", "preview"], keys: "Mod+KeyF", web: "" },
  { id: "window.commands", label: "COMMANDS", scope: "global", keys: "Mod+KeyK" },
];

const BY_ID = new Map(SHORTCUTS.map((shortcut) => [shortcut.id, shortcut]));

const scopesOf = ({ scope }: ShortcutDef): ShortcutScope[] => (Array.isArray(scope) ? scope : [scope]);

/** The heading a shortcut is listed under, the general one when it works in several places. */
export const groupOf = ({ group, scope }: ShortcutDef): ShortcutGroup => group ?? (Array.isArray(scope) ? "global" : scope);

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

export const clicksAside = ({ button, ctrlKey, metaKey }: MouseEvent): boolean =>
  button === MIDDLE_BUTTON || (button === MAIN_BUTTON && (APPLE ? metaKey : ctrlKey));

/** Whether a shortcut answers to a digit from 1 to 9 instead of to one key. */
export const isNumbered = ({ keys }: ShortcutDef): boolean => keys.endsWith(ANY_DIGIT);

const anyDigitOf = (pressed: string): string => pressed.replace(ONE_DIGIT, ANY_DIGIT);

const covers = (keys: string, pressed: string): boolean => keys === pressed || keys === anyDigitOf(pressed);

/** What a shortcut keeps when someone presses keys for it, null when they do not fit it. */
export const assignedKeys = (id: string, pressed: string): string | null => {
  const shortcut = BY_ID.get(id);
  if (!shortcut || !isNumbered(shortcut)) return pressed;
  return ONE_DIGIT.test(pressed) ? anyDigitOf(pressed) : null;
};

const pressesOf = (keys: string): string[] => {
  if (!keys) return [];
  return keys.endsWith(ANY_DIGIT) ? DIGITS.map((digit) => `${keys}${digit}`) : [keys];
};

const keyLabel = (code: string): string => {
  if (NAMED_KEYS[code]) return NAMED_KEYS[code];
  if (code.startsWith("Key")) return code.slice(3);
  if (code.startsWith("Digit")) return code.slice(5);
  if (code.startsWith("Numpad")) return code.slice(6);
  return code;
};

const THIN_SPACE = " ";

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

export type ShortcutHandler = (digit: number) => boolean | void;

const slotOf = (id: string, scope: ShortcutScope) => `${scope} ${id}`;

class Shortcuts {
  readonly #custom = $derived(store.get<ShortcutKeys>(CUSTOM_KEY, {}));
  #handlers = new SvelteMap<string, ShortcutHandler[]>();

  get custom() {
    return this.#custom;
  }

  register(id: string, handler: ShortcutHandler, scope?: ShortcutScope): () => void {
    const shortcut = BY_ID.get(id);
    if (!shortcut) return () => {};
    const slot = slotOf(id, scope ?? scopesOf(shortcut)[0]);
    const claimed = untrack(() => this.#handlers.get(slot)) ?? [];
    claimed.push(handler);
    this.#handlers.set(slot, claimed);
    return () => {
      const current = untrack(() => this.#handlers.get(slot));
      if (!current) return;
      const index = current.lastIndexOf(handler);
      if (index >= 0) current.splice(index, 1);
      if (!current.length) this.#handlers.delete(slot);
    };
  }

  handle(event: KeyboardEvent, scopes: ShortcutScope[]): boolean {
    return this.dispatch(signature(event), scopes);
  }

  dispatch(keys: string, scopes: ShortcutScope[]): boolean {
    const digit = Number(ONE_DIGIT.exec(keys)?.[1] ?? 0);
    return scopes.some((scope) => {
      const id = this.idFor(keys, scope);
      return id !== null && this.run(id, [scope], digit);
    });
  }

  run(id: string, scopes: ShortcutScope[], digit = 0): boolean {
    return scopes.some((scope) => {
      const handler = this.#handlers.get(slotOf(id, scope))?.at(-1);
      return handler ? handler(digit) !== false : false;
    });
  }

  available(scopes: ShortcutScope[]): ShortcutDef[] {
    return SHORTCUTS.filter(({ id }) => scopes.some((scope) => this.#handlers.has(slotOf(id, scope))));
  }

  /** Every key press the available shortcuts of these scopes answer to. */
  presses(scopes: ShortcutScope[], except: Set<string> = new Set()): string[] {
    return this.available(scopes)
      .filter((shortcut) => !except.has(shortcut.id))
      .flatMap((shortcut) => pressesOf(this.keys(shortcut.id)));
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

  idFor(keys: string, scope: ShortcutScope): string | null {
    return SHORTCUTS.find((shortcut) => scopesOf(shortcut).includes(scope) && covers(this.keys(shortcut.id), keys))?.id ?? null;
  }

  answers(keys: string, ids: string[]): boolean {
    return ids.some((id) => covers(this.keys(id), keys));
  }

  set(id: string, keys: string) {
    this.replace({ ...this.#custom, [id]: keys });
  }

  replace(custom: ShortcutKeys) {
    store.set(CUSTOM_KEY, custom);
  }
}

const overlaps = (scopes: ShortcutScope[], others: ShortcutScope[]): boolean =>
  scopes.includes("global") || others.includes("global") || scopes.some((scope) => others.includes(scope));

export const conflicts = (id: string, keys: string, custom: ShortcutKeys): ShortcutDef[] => {
  const chosen = BY_ID.get(id);
  if (!chosen) return [];
  return SHORTCUTS.filter((shortcut) => {
    const taken = keysIn(shortcut.id, custom);
    return (
      shortcut.id !== id &&
      (covers(taken, keys) || covers(keys, taken)) &&
      overlaps(scopesOf(chosen), scopesOf(shortcut))
    );
  });
};

export const shortcuts = new Shortcuts();
