import { untrack } from "svelte";
import { SvelteSet } from "svelte/reactivity";
import {
  emptyModState,
  FULL_SEAT,
  lookSite,
  THEME_LOOK,
  THEME_SCENE,
  themeImageSite,
  toModCompletions,
  toModImagePiece,
  toModLook,
  toModPromptBox,
  type ModAction,
  type ModActionFields,
  type ModChild,
  type ModCompletions,
  type ModComponent,
  type ModDrawn,
  type ModFillMode,
  type ModFocus,
  type ModNode,
  type ModPromptBox,
  type ModRenderSite,
  type ModRequest,
  type ModScroll,
  type ModSiteTarget,
  type ModState,
  type ModStroke,
  type ModToast,
} from "$lib/data/modModels";
import type { SuggestionPicker } from "$lib/markdown/cconnectBlock";
import { serverStatus } from "$lib/data/serverStatus.svelte";
import { settings } from "$lib/data/settings.svelte";
import { NOTICE_MS } from "$lib/ui/motion";
import { ModClients } from "./modClients.svelte";

export interface ModPort {
  render: (site: ModRenderSite, rid: number) => void;
  act: (action: ModAction, fields: ModActionFields, rid?: number) => void;
  answer: (id: string, answer: Record<string, unknown>) => void;
  clientModule: (plugin: string, rid: number) => void;
}

export interface ModHost {
  read: () => { text: string; cursor: number };
  fill: (text: string, mode: ModFillMode) => boolean;
  suggest: (text: string) => boolean;
  copy: (text: string) => Promise<boolean>;
  selection: () => string;
  view: (agentId: string | null) => boolean;
  pickSuggestion: SuggestionPicker | null;
}

export const BAND_ID = "above-prompt";

class BandState {
  get hidden() {
    return settings.modBandHidden;
  }

  toggle() {
    settings.modBandHidden = !settings.modBandHidden;
  }
}

export const band = new BandState();

const REPLY_MS = 15000;

type Hooked = "probing" | boolean;

type Asked = "acting" | "settling" | null;

const WORKED: ModAction[] = ["input", "select"];

const keyOf = (component: ModComponent, instanceId: string) => `${component}:${instanceId}`;

const LASTING_SITES: ModComponent[] = ["Pane", "AbovePrompt", "SessionMode", "PromptHint", "Spinner", "AskUserQuestion", "Theme"];

const IMAGE_TYPES = { jpeg: "image/jpeg", png: "image/png" } as const;

const bytesOf = (base64: string): Uint8Array => Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));

const PER_TURN_SITES: ModComponent[] = ["Spinner"];

const lastingKey = (key: string) => LASTING_SITES.some((component) => key.startsWith(`${component}:`));

const lastingOnly = <T>(record: Record<string, T>): Record<string, T> =>
  Object.fromEntries(Object.entries(record).filter(([key]) => lastingKey(key)));

const lastButton = (node: ModChild, hotkey: string): ModNode | null => {
  if (typeof node === "string") return null;
  let found = node.type === "Button" && node.press && node.props.hotkey === hotkey ? node : null;
  for (const child of node.children) found = lastButton(child, hotkey) ?? found;
  return found;
};

const pressable = (node: ModChild, plugin: string, key: string): ModNode | null => {
  if (typeof node === "string") return null;
  if (node.press?.plugin === plugin && node.props.key === key) return node;
  for (const child of node.children) {
    const found = pressable(child, plugin, key);
    if (found) return found;
  }
  return null;
};

export class ModSurface {
  state = $state<ModState>(emptyModState());
  toasts = $state<ModToast[]>([]);
  suggestion = $state<string | null>(null);
  focusTarget = $state<ModFocus | null>(null);
  scrollTarget = $state<ModScroll | null>(null);
  raised = $state<string | null>(null);
  full = $state<string | null>(null);
  readonly hotScopes = new SvelteSet<string>();
  readonly clients: ModClients;
  host = $state.raw<ModHost | null>(null);
  #drawn = $state<Record<string, ModDrawn>>({});
  #drawnColumns = $state<Record<string, number>>({});
  #sentColumns = new Map<string, number>();

  #mounted = new Map<string, ModRenderSite>();
  #signatures = new Map<string, string>();
  #latest = new Map<string, number>();
  #timers = new Map<number, ReturnType<typeof setTimeout>>();
  #hooked = new Map<ModComponent, Hooked>();
  #waiting = new Map<ModComponent, Set<string>>();
  #replies = new Map<number, (answer: unknown) => void>();
  #owed = new Set<string>();
  #redraw = new Set<string>();
  #pressing = new Map<string, number>();
  #landing = new Map<string, (() => void)[]>();
  #images = new Map<string, Promise<string | null>>();
  #urls = new Set<string>();
  #rid = 0;
  #toastId = 0;
  #seq = 0;
  #stale = false;
  #transcript: string | null = null;
  #asked: Asked = null;

  constructor(private readonly port: ModPort) {
    this.clients = new ModClients(this);
  }

  readonly shown = $derived(
    this.state.panes.find((pane) => pane.id === this.state.shownId) ?? this.state.panes[0] ?? null,
  );

  readonly fullPane = $derived(this.state.panes.find((pane) => pane.id === this.full) ?? null);

  readonly look = $derived(
    serverStatus.unavailable
      ? null
      : toModLook(this.#drawn[keyOf("Theme", THEME_LOOK)] ?? null, this.#drawn[keyOf("Theme", THEME_SCENE)] ?? null),
  );

  image(id: string, type: keyof typeof IMAGE_TYPES): Promise<string | null> {
    let loading = this.#images.get(id);
    if (!loading) {
      loading = this.#fetchImage(id, IMAGE_TYPES[type]);
      this.#images.set(id, loading);
    }
    return loading;
  }

  async #fetchImage(id: string, type: string): Promise<string | null> {
    const parts: Uint8Array[] = [];
    for (let index = 0, of = 1; index < of; index++) {
      const answer = await this.#reply((rid) => this.port.render(lookSite(themeImageSite(id, index)), rid));
      const piece = toModImagePiece(answer as ModDrawn | null);
      if (!piece || piece.index !== index) return null;
      of = piece.of;
      parts.push(bytesOf(piece.data));
    }
    const url = URL.createObjectURL(new Blob(parts as BlobPart[], { type }));
    this.#urls.add(url);
    return url;
  }

  get seq(): number {
    return this.#seq;
  }

  drawing(component: ModComponent, instanceId: string): ModDrawn | null {
    return this.#drawn[keyOf(component, instanceId)] ?? null;
  }

  tree(component: ModComponent, instanceId: string): ModNode | null {
    return this.drawing(component, instanceId)?.tree ?? null;
  }

  drawn(component: ModComponent, instanceId: string): boolean {
    return keyOf(component, instanceId) in this.#drawn;
  }

  drawnFor(component: ModComponent, instanceId: string, columns: number): boolean {
    return this.drawnColumns(component, instanceId) === columns;
  }

  drawnColumns(component: ModComponent, instanceId: string): number {
    return this.#drawnColumns[keyOf(component, instanceId)] ?? 0;
  }

  mount(site: ModRenderSite): () => void {
    const key = keyOf(site.component, site.instanceId);
    const signature = JSON.stringify(site);
    this.#mounted.set(key, site);
    untrack(() => {
      if (this.#signatures.get(key) === signature && key in this.#drawn) return;
      this.#signatures.set(key, signature);
      this.#request(key);
    });
    return () => {
      if (this.#mounted.get(key) !== site) return;
      this.#mounted.delete(key);
      if (PER_TURN_SITES.includes(site.component)) this.#signatures.delete(key);
      if (site.component === "Theme") delete this.#drawn[key];
      this.#waiting.get(site.component)?.delete(key);
    };
  }

  act(action: ModAction, fields: ModActionFields) {
    if (WORKED.includes(action) && this.#asked !== "acting") this.#asked = "settling";
    this.port.act(action, fields);
  }

  ask(action: ModAction, fields: ModActionFields): Promise<unknown> {
    return this.#reply((rid) => this.port.act(action, fields, rid));
  }

  clientModule(plugin: string): Promise<unknown> {
    return this.#reply((rid) => this.port.clientModule(plugin, rid));
  }

  async complete(text: string, cursor: number): Promise<ModCompletions | null> {
    if (!this.state.surface) return null;
    return toModCompletions(await this.ask("prompt_autocomplete", { text, cursor }), cursor);
  }

  async edit(text: string, cursor: number, stroke: ModStroke | null, by: "person" | "app"): Promise<ModPromptBox | null> {
    if (!this.state.surface) return null;
    return toModPromptBox(await this.ask("prompt_edit", { text, cursor, by, ...(stroke && { stroke }) }));
  }

  reply(rid: number, answer: unknown) {
    this.#replies.get(rid)?.(answer);
  }

  asked() {
    this.#asked = "acting";
  }

  settled() {
    if (this.#asked === "acting") this.#asked = "settling";
  }

  holdKeys(id: string, held: boolean) {
    const wanted = held ? id : null;
    if (this.state.focusedId !== wanted) this.act("focus", { id: wanted });
  }

  enterFull(id: string) {
    this.full = id;
  }

  leaveFull() {
    this.full = null;
    this.#asked = null;
  }

  async press(node: ModNode, site: ModSiteTarget, href?: string) {
    if (!node.press) return;
    this.asked();
    const key = typeof node.props.key === "string" ? node.props.key : undefined;
    const at = keyOf(site.component, site.instanceId);
    const link = href === undefined ? {} : { href };
    this.#pressing.set(at, (this.#pressing.get(at) ?? 0) + 1);
    try {
      if ((await this.#reached({ ...node.press, key, ...link })) || !key) return;
      await this.#landed(at);
      const tree = this.tree(site.component, site.instanceId);
      const fresh = tree ? pressable(tree, node.press.plugin, key) : null;
      if (fresh?.press && fresh.press.handle !== node.press.handle) await this.#reached({ ...fresh.press, key, ...link });
    } finally {
      this.#release(at);
      this.settled();
    }
  }

  hotkey(component: ModComponent, instanceId: string, key: string): boolean {
    if (component === "AbovePrompt" && band.hidden) return false;
    const tree = this.tree(component, instanceId);
    const button = tree ? lastButton(tree, key.toLowerCase()) : null;
    if (button) void this.press(button, { component, instanceId });
    return button !== null;
  }

  applyState(state: ModState) {
    const attached = state.surface && (this.#stale || !this.state.surface);
    this.#stale = false;
    this.#seat(state);
    this.state = state;
    this.clients.prune((site) => site.component !== "Pane" || state.panes.some((pane) => pane.id === site.instance_id));
    if (!state.surface) {
      this.#drawn = {};
      this.#hooked.clear();
      this.clients.reset();
    } else if (attached) this.invalidate();
  }

  invalidate(sites: ModSiteTarget[] | null = null) {
    if (sites) {
      for (const site of sites) {
        const key = keyOf(site.component, site.instanceId);
        if (this.#mounted.has(key)) this.#request(key);
        else this.#signatures.delete(key);
      }
      return;
    }
    this.#hooked.clear();
    this.#waiting.clear();
    for (const key of [...this.#signatures.keys()]) if (!this.#mounted.has(key)) this.#signatures.delete(key);
    for (const key of this.#mounted.keys()) this.#request(key);
  }

  showTranscript(sessionId: string | null) {
    if (sessionId === this.#transcript) return;
    this.#transcript = sessionId;
    const rows = Object.keys(this.#drawn).filter((key) => !lastingKey(key));
    if (!rows.length) return;
    this.#drawn = lastingOnly(this.#drawn);
    this.#drawnColumns = lastingOnly(this.#drawnColumns);
    for (const key of rows) this.#signatures.delete(key);
  }

  nameTranscript(sessionId: string) {
    this.#transcript ??= sessionId;
  }

  seed(component: ModComponent, instanceId: string, drawn: ModDrawn) {
    this.#drawn[keyOf(component, instanceId)] = drawn;
    this.#hooked.set(component, true);
    this.clients.announce(drawn.clientModules);
  }

  receive(rid: number, component: ModComponent, instanceId: string, drawn: ModDrawn) {
    if (this.#replies.has(rid)) {
      this.reply(rid, drawn);
      return;
    }
    const key = keyOf(component, instanceId);
    if (this.#latest.get(key) !== rid) return;
    this.#drawn[key] = drawn;
    this.#drawnColumns[key] = this.#sentColumns.get(key) ?? 0;
    this.clients.announce(drawn.clientModules);
    if (this.#hooked.get(component) === "probing") {
      this.#hooked.set(component, drawn.hooked);
      const waiting = this.#waiting.get(component);
      this.#waiting.delete(component);
      if (drawn.hooked) for (const next of waiting ?? []) this.#request(next);
    }
    this.#owed.delete(key);
    this.#land(key);
    if (this.#redraw.delete(key)) this.#request(key);
  }

  whenDrawn(): Promise<void> {
    return Promise.all([...this.#owed].map((key) => this.#nextLanding(key))).then(() => undefined);
  }

  focus(component: ModComponent, instanceId: string, plugin: string, key: string) {
    this.focusTarget = { component, instanceId, plugin, key, seq: ++this.#seq };
  }

  scroll(component: ModComponent, instanceId: string, offset: number, followEnd: boolean) {
    this.scrollTarget = { component, instanceId, offset, followEnd, seq: ++this.#seq };
  }

  async answer(request: ModRequest) {
    this.port.answer(request.id, await this.#answerFor(request));
  }

  async #answerFor(request: ModRequest): Promise<Record<string, unknown>> {
    const host = this.host;
    switch (request.kind) {
      case "prompt_fill":
        return { filled: host?.fill(request.text, request.mode) ?? false };
      case "prompt_suggest":
        return { shown: host?.suggest(request.text) ?? false };
      case "prompt_read":
        return host?.read() ?? { text: "", cursor: 0 };
      case "copy":
        return { copied: (await host?.copy(request.text)) ?? false };
      case "selection": {
        const text = host?.selection() ?? "";
        return text ? { text } : {};
      }
      case "view":
        return { shown: host?.view(request.agentId) ?? false };
    }
  }

  toast(plugin: string | null, text: string, timeoutMs: number | null) {
    for (const old of this.toasts.filter((item) => item.plugin === plugin)) this.dismissToast(old.id);
    const id = ++this.#toastId;
    this.toasts = [...this.toasts, { id, plugin, text }];
    this.#timers.set(id, setTimeout(() => this.dismissToast(id), timeoutMs ?? NOTICE_MS));
  }

  #seat(state: ModState) {
    const seated = (panes: ModState["panes"]) => new Set(panes.filter((pane) => pane.placement === FULL_SEAT).map((pane) => pane.id));
    const before = seated(this.state.panes);
    const now = seated(state.panes);
    if (this.full && (!state.surface || !now.has(this.full))) this.full = null;
    const earned = this.#asked && !this.full ? [...now].find((id) => !before.has(id)) : undefined;
    if (earned) this.full = earned;
    if (earned || this.#asked === "settling") this.#asked = null;
  }

  dismissToast(id: number) {
    clearTimeout(this.#timers.get(id));
    this.#timers.delete(id);
    this.toasts = this.toasts.filter((item) => item.id !== id);
  }

  rebind() {
    for (const timer of this.#timers.values()) clearTimeout(timer);
    for (const resolve of this.#replies.values()) resolve(null);
    this.#timers.clear();
    this.#latest.clear();
    this.#signatures.clear();
    this.#hooked.clear();
    this.#waiting.clear();
    this.#replies.clear();
    this.toasts = [];
    this.suggestion = null;
    this.focusTarget = null;
    this.scrollTarget = null;
    this.hotScopes.clear();
    this.#owed.clear();
    this.#redraw.clear();
    for (const key of [...this.#landing.keys()]) this.#land(key);
    this.#stale = true;
  }

  reset() {
    this.rebind();
    this.#stale = false;
    this.#transcript = null;
    this.full = null;
    this.#asked = null;
    this.#drawn = {};
    for (const url of this.#urls) URL.revokeObjectURL(url);
    this.#urls.clear();
    this.#images.clear();
    this.clients.reset();
    this.state = emptyModState();
  }

  #reply(send: (rid: number) => void): Promise<unknown> {
    const rid = ++this.#rid;
    return new Promise((resolve) => {
      const timer = setTimeout(() => settle(null), REPLY_MS);
      const settle = (answer: unknown) => {
        clearTimeout(timer);
        this.#replies.delete(rid);
        resolve(answer);
      };
      this.#replies.set(rid, settle);
      send(rid);
    });
  }

  async #reached(fields: ModActionFields): Promise<boolean> {
    const answer = (await this.ask("press", fields)) as { handled?: boolean } | null;
    return answer?.handled !== false;
  }

  #landed(key: string): Promise<void> {
    if (!this.#owed.has(key)) this.#draw(key);
    if (!this.#owed.has(key)) return Promise.resolve();
    return this.#nextLanding(key);
  }

  #nextLanding(key: string): Promise<void> {
    return new Promise((resolve) => this.#landing.set(key, [...(this.#landing.get(key) ?? []), resolve]));
  }

  #land(key: string) {
    const waiting = this.#landing.get(key);
    this.#landing.delete(key);
    for (const resolve of waiting ?? []) resolve();
  }

  #release(key: string) {
    const left = (this.#pressing.get(key) ?? 1) - 1;
    if (left > 0) {
      this.#pressing.set(key, left);
      return;
    }
    this.#pressing.delete(key);
    if (this.#redraw.delete(key)) this.#request(key);
  }

  #request(key: string) {
    if (this.#owed.has(key) || this.#pressing.has(key)) {
      this.#redraw.add(key);
      return;
    }
    this.#draw(key);
  }

  #draw(key: string) {
    const site = this.#mounted.get(key);
    if (!site || !this.state.surface) return;
    const hooked = this.#hooked.get(site.component);
    if (hooked === false) return;
    if (hooked === "probing") {
      if (this.#latest.has(key) && key in this.#drawn) this.#send(key, site);
      else this.#waiting.set(site.component, new Set([...(this.#waiting.get(site.component) ?? []), key]));
      return;
    }
    if (hooked === undefined) this.#hooked.set(site.component, "probing");
    this.#send(key, site);
  }

  #send(key: string, site: ModRenderSite) {
    const rid = ++this.#rid;
    this.#latest.set(key, rid);
    this.#sentColumns.set(key, site.columns);
    this.#owed.add(key);
    this.port.render(site, rid);
  }
}
