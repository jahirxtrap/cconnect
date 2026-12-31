import { untrack } from "svelte";
import { backend } from "$lib/services/backend.svelte";
import { dismissPending, dismissTop, pushDismiss, settleLayers } from "$lib/app/dismissStack";
import { screenLayers } from "$lib/app/screenLayers.svelte";
import {
  advance,
  canAdvance,
  canRetreat,
  currentUrl,
  landed,
  movedAhead,
  pushEntry,
  replaceEntry,
  retreat,
  rewind,
  rewound,
} from "$lib/app/historyLedger";
import type { PreviewKind } from "$lib/data/previewKind";
import type { DrawingSource } from "$lib/markdown/drawing";
import type { FileChange } from "$lib/services/sessionsApi";
import type { InfoSection } from "$lib/ui/infoSections";
import { isTauri, isTouch } from "$lib/platform";
import { can } from "$lib/platform/appWindow";
import { fullscreen } from "$lib/platform/fullscreen.svelte";
import { layout } from "$lib/platform/layout.svelte";
import { coverSelection } from "$lib/platform/selection";
import { followSideButtons } from "$lib/platform/sideButtons";
import type { PaneRole } from "$lib/screens/chat/tabs.svelte";
import { latest, Trails, type Onward } from "./trails.svelte";
import { environmentBound, sameViewing, type Viewing } from "./viewer.svelte";

export const ROUTES = [
  "/settings",
  "/claude",
  "/monitor",
  "/shared",
  "/project",
  "/ssh",
  "/notes",
  "/browser",
] as const;

export type Route = (typeof ROUTES)[number] | "/";

const baseOf = (path: string): Route => {
  const base = (ROUTES as readonly string[]).find((route) => path === route || path.startsWith(`${route}/`));
  return (base as Route) ?? "/";
};

const subOf = (path: string): string | null => {
  const base = (ROUTES as readonly string[]).find((route) => path.startsWith(`${route}/`));
  return base ? decodeURIComponent(path.slice(base.length + 1)) || null : null;
};

export interface PreviewLinks {
  resolve: (href: string) => (() => void) | null;
  wiki: boolean;
}

export interface PreviewRequest {
  url: string;
  name: string;
  kind?: PreviewKind | null;
  onDelete: (() => void) | null;
  links?: PreviewLinks | null;
  poster?: string | null;
  gallery?: PreviewRequest[] | null;
  drawing?: DrawingSource | null;
  file?: Blob | null;
  missing?: boolean;
  facts?: InfoSection[];
  line?: number | null;
  change?: Promise<FileChange | null> | null;
}

const WEB_BLOCKED: Route[] = ["/ssh", "/browser", "/project"];

const CENTERED: Route[] = ["/settings", "/claude", "/monitor", "/shared", "/ssh", "/notes"];

const blocked = (route: Route) => (!can.routes && route !== "/") || (!isTauri && WEB_BLOCKED.includes(route));

const currentRoute = (): Route => {
  const route = baseOf(window.location.pathname);
  return blocked(route) ? "/" : route;
};

type BackStep = () => (() => unknown) | null | undefined;

type ForwardStep = () => Onward | null;

interface Viewed {
  viewing: Viewing | null;
  dock: PaneRole | null;
  under: number;
}

const sameViewed = (one: Viewed, other: Viewed): boolean =>
  one.under === other.under &&
  (one.viewing && other.viewing ? sameViewing(one.viewing, other.viewing) : one.viewing === other.viewing);

interface InterceptOptions {
  forward?: ForwardStep;
  system?: boolean;
  screen?: boolean;
}

interface Interceptor extends Required<Omit<InterceptOptions, "forward">> {
  step: BackStep;
  forward?: ForwardStep;
}

const RIGHT_EDGE = 1;

class Navigation {
  route = $state<Route>(currentRoute());
  sub = $state<string | null>(subOf(window.location.pathname));
  settingsHighlight = $state<string | null>(null);
  sharedTarget = $state<string | null>(null);
  viewing = $state.raw<Viewing | null>(null);
  dock = $state<PaneRole | null>(null);

  readonly chatCovered = $derived(this.route !== "/" || this.viewing !== null);

  #underneath: Viewing[] = [];
  #viewings = new Trails<Viewed>(sameViewed);

  get opened(): Viewing[] {
    return this.viewing ? [...this.#underneath, this.viewing] : [];
  }

  #endViewing() {
    this.viewing = null;
    this.dock = null;
    this.#underneath = [];
  }

  readonly chatActive = $derived(this.route === "/");

  readonly centered = $derived(!layout.mobile && CENTERED.includes(this.route));

  besideHeld = $state(false);

  readonly routeLocked = $derived(this.besideHeld && this.chatActive && !layout.mobile);

  #here = window.location.href;

  #landings = new Set<(arrived: boolean) => void>();

  push(state: unknown, url: string) {
    pushEntry(state, url);
    this.#here = window.location.href;
  }

  replace(state: unknown, url: string) {
    replaceEntry(state, url);
    this.#here = window.location.href;
  }

  onLanding(listener: (arrived: boolean) => void) {
    this.#landings.add(listener);
    return () => void this.#landings.delete(listener);
  }

  start() {
    if (blocked(baseOf(window.location.pathname))) {
      this.replace(null, "/");
    }
    if (!backend.configured) {
      if (window.location.pathname === "/") this.push(null, "/settings");
      this.route = "/settings";
    }

    window.__cconnectBack = () => {
      if (dismissTop() || this.close() || this.route === "/") return;
      this.settingsHighlight = null;
      this.sharedTarget = null;
      retreat();
    };
    window.__cconnectBackPull = (progress, edge) => {
      screenLayers.pull = progress && this.#leavesScreen ? { progress, side: edge === RIGHT_EDGE ? -1 : 1 } : null;
    };

    $effect(() => window.AndroidBack?.handles(this.#handlesBack));

    $effect(() => {
      if (window.AndroidFullscreen && fullscreen.element) {
        return pushDismiss(() => void fullscreen.leave(), { modal: false, covering: false });
      }
    });

    $effect(() => {
      if (this.chatCovered) return coverSelection();
    });

    $effect(() => {
      void this.route;
      if (!isTouch) getSelection()?.removeAllRanges();
    });

    $effect(() => followSideButtons((step) => (step === "back" ? this.back() : this.forward())));

    $effect(() => {
      const onPopState = () => {
        const rewound = landed();
        const leaving = this.#leaving;
        this.#leaving = false;
        const arrived = !rewound && (movedAhead() ? this.#reach() : !this.#stepBack(leaving));
        this.#here = window.location.href;
        settleLayers();
        this.#landings.forEach((listener) => listener(arrived));
      };
      window.addEventListener("popstate", onPopState);
      return () => window.removeEventListener("popstate", onPopState);
    });
  }

  reaches(route: Route): boolean {
    return !blocked(route);
  }

  navigate(target: Route) {
    if (blocked(target) || (this.route === target && this.sub === null)) return;
    const sibling = this.centered && target !== "/";
    this.sub = null;
    this.#leaving = false;
    if (sibling) this.replace(null, target);
    else this.push(null, target);
    this.route = target;
  }

  showChat() {
    if (this.centered) this.navigate("/");
  }

  openSub(value: string) {
    if (this.sub === value) return;
    this.sub = value;
    this.push(null, `${this.route}/${encodeURIComponent(value)}`);
  }

  showSub(value: string) {
    if (this.sub === value) return;
    this.sub = value;
    this.replace(null, `${this.route}/${encodeURIComponent(value)}`);
  }

  closeSub() {
    if (this.sub !== null) retreat();
  }

  clearSub() {
    if (this.sub === null) return;
    this.sub = null;
    this.replace(null, this.route);
  }

  openSettings(highlight: string | null = null) {
    if (blocked("/settings")) return;
    this.settingsHighlight = highlight;
    this.#closingSettings = false;
    if (this.route === "/settings") {
      this.clearSub();
      return;
    }
    this.navigate("/settings");
  }

  closeSettings() {
    if (this.route !== "/settings" || this.#closingSettings) return;
    this.#closingSettings = true;
    this.back();
  }

  openClaude(highlight: string | null = null) {
    this.settingsHighlight = highlight;
    this.navigate("/claude");
  }

  openClaudeSub(sub: string) {
    this.navigate("/claude");
    this.openSub(sub);
  }

  async openShared(target: string | null = null) {
    if (this.viewing) {
      this.leaveViewing();
      await rewound();
    }
    this.sharedTarget = target;
    this.navigate("/shared");
  }

  openViewing(viewing: Viewing, dock: PaneRole | null = null) {
    const repeated = this.viewing && sameViewing(this.viewing, viewing);
    this.#show(viewing, dock);
    if (!repeated) this.push({ overlay: "viewing" }, window.location.href);
  }

  #show(viewing: Viewing, dock: PaneRole | null) {
    const shown = this.viewing;
    this.viewing = viewing;
    if (!shown) this.dock = dock;
    else if (!sameViewing(shown, viewing)) this.#underneath = [...this.#underneath, shown];
  }

  #viewed = (): Viewed => ({ viewing: this.viewing, dock: this.dock, under: this.#underneath.length });

  #viewingAhead(reopen: (viewing: Viewing, dock: PaneRole | null) => void): Onward | null {
    return this.#viewings.ahead(
      currentUrl(),
      this.#viewed(),
      ({ viewing, dock }) => viewing && (() => reopen(viewing, dock)),
    );
  }

  closeViewing() {
    if (this.viewing) retreat();
  }

  leaveViewing() {
    if (!this.viewing) return;
    rewind(this.#underneath.length + 1);
    this.#endViewing();
  }

  leaveEnvironment() {
    this.#viewings.clear();
    if (environmentBound(this.opened)) this.leaveViewing();
  }

  intercept(step: BackStep, { forward, system = false, screen = false }: InterceptOptions = {}) {
    $effect.pre(() => {
      const entry = { step, forward, system, screen };
      untrack(() => (this.#interceptors = [...this.#interceptors, entry]));
      return () => {
        this.#interceptors = this.#interceptors.filter((item) => item !== entry);
      };
    });
  }

  close(leaving = false): boolean {
    if (this.viewing) {
      this.closeViewing();
      return true;
    }
    return this.#dismiss(leaving);
  }

  forward() {
    if (this.#onward) this.#onward.go();
    else if (!this.routeLocked) advance();
  }

  back() {
    if (dismissTop() || this.close(true)) return;
    if (this.routeLocked) return;
    this.settingsHighlight = null;
    this.sharedTarget = null;
    this.#leaving = true;
    retreat();
  }

  #reach(): boolean {
    if (window.history.state) {
      const again = this.#viewingAhead((viewing, dock) => this.#show(viewing, dock));
      if (again) again.go();
      else rewind(1);
      return false;
    }
    this.#arrive();
    return true;
  }

  #stepBack(leaving: boolean): boolean {
    if (dismissTop()) {
      if (isTauri) this.push(null, this.#here);
      return true;
    }
    if (this.viewing) {
      this.#viewings.leave(window.location.href, this.#viewed, () => {
        const previous = this.#underneath.pop();
        if (previous) this.viewing = previous;
        else this.#endViewing();
      });
      return true;
    }
    if (this.#dismiss(leaving)) {
      this.push(null, this.#here);
      return true;
    }
    this.#arrive();
    return false;
  }

  #arrive() {
    const route = currentRoute();
    if (route !== this.route) this.besideHeld = false;
    this.route = route;
    this.sub = subOf(window.location.pathname);
    this.#closingSettings = false;
  }

  #dismiss(leaving = false): boolean {
    const top = this.#interceptors.findLast(({ step, system }) => !(leaving && system) && step());
    top?.step()?.();
    return top !== undefined;
  }

  #closingSettings = false;

  #leaving = false;

  #interceptors = $state.raw<Interceptor[]>([]);

  readonly #onward = $derived(
    latest([
      this.#viewingAhead((viewing, dock) => this.openViewing(viewing, dock)),
      ...(this.viewing ? [] : this.#interceptors.map(({ forward }) => forward?.() ?? null)),
    ]),
  );

  readonly canGoForward = $derived(this.#onward !== null || (!this.routeLocked && canAdvance()));

  readonly canGoBack = $derived(
    this.viewing !== null ||
      this.#interceptors.some(({ step, system }) => !system && step()) ||
      (!this.routeLocked && canRetreat()),
  );

  readonly #handlesBack = $derived(
    this.route !== "/" || this.viewing !== null || dismissPending() || this.#interceptors.some(({ step }) => step()),
  );

  readonly #leavesScreen = $derived.by(() => {
    if (dismissPending()) return false;
    if (this.viewing) return !this.#underneath.length;
    const top = this.#interceptors.findLast(({ step }) => step());
    return top ? top.screen : this.route !== "/";
  });
}

export const navigation = new Navigation();
