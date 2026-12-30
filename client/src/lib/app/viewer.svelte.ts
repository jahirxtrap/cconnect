import { otherPane, PANE_ROLES } from "$lib/screens/chat/paneSurface";
import type { PaneRole } from "$lib/screens/chat/tabs.svelte";
import type { PreviewRequest } from "./navigation.svelte";
import { Trails, type Onward } from "./trails.svelte";

export type DatabaseObjectKind = "table" | "view" | "console";

export interface DatabaseObjectRef {
  connection: string;
  database: string | null;
  schema: string | null;
  name: string;
  kind: DatabaseObjectKind;
}

export interface ProjectFileRef {
  project: string;
  path: string;
  status: string;
}

export type Viewing =
  | { kind: "preview"; request: PreviewRequest }
  | { kind: "file"; file: ProjectFileRef }
  | { kind: "object"; object: DatabaseObjectRef };

export interface Placed {
  viewing: Viewing;
  from: PaneRole;
  under: Viewing[];
}

type Slots = Record<PaneRole, Placed | null>;

const EMPTY: Slots = { center: null, right: null };

export const sameObject = (one: DatabaseObjectRef | null, other: DatabaseObjectRef): boolean =>
  !!one &&
  one.connection === other.connection &&
  one.database === other.database &&
  one.kind === other.kind &&
  (other.kind === "console" || (one.schema === other.schema && one.name === other.name));

export const sameViewing = (one: Viewing, other: Viewing): boolean => {
  if (one.kind === "preview" && other.kind === "preview") return one.request.url === other.request.url;
  if (one.kind === "file" && other.kind === "file") {
    return one.file.project === other.file.project && one.file.path === other.file.path;
  }
  return one.kind === "object" && other.kind === "object" && sameObject(one.object, other.object);
};

const samePlaced = (one: Placed | null, other: Placed | null): boolean =>
  one && other ? sameViewing(one.viewing, other.viewing) && one.under.length === other.under.length : one === other;

const slots = (slot: (role: PaneRole) => Placed | null): Slots => ({ center: slot("center"), right: slot("right") });

const openedIn = (placed: Placed | null): Viewing[] => (placed ? [...placed.under, placed.viewing] : []);

export const environmentBound = (opened: Viewing[]): boolean => opened.some(({ kind }) => kind !== "preview");

class Viewer {
  #placed = $state.raw<Slots>(EMPTY);
  #shelves = new Map<string, Slots>();
  #trails = new Trails<Placed | null>(samePlaced);

  readonly #shown = $derived(PANE_ROLES.flatMap((role) => this.#placed[role]?.viewing ?? []));

  readonly file = $derived(this.#shown.flatMap((viewing) => (viewing.kind === "file" ? viewing.file : []))[0] ?? null);

  readonly object = $derived(this.#shown.flatMap((viewing) => (viewing.kind === "object" ? viewing.object : []))[0] ?? null);

  get opened(): Viewing[] {
    return [this.#placed, ...this.#shelves.values()].flatMap((kept) => PANE_ROLES.flatMap((role) => openedIn(kept[role])));
  }

  at(role: PaneRole): Placed | null {
    return this.#placed[role];
  }

  openedFrom(role: PaneRole): PaneRole | null {
    return PANE_ROLES.find((place) => this.#placed[place]?.from === role) ?? null;
  }

  put(role: PaneRole, placed: Placed | null) {
    if (placed !== this.#placed[role]) this.#placed = { ...this.#placed, [role]: placed };
  }

  leave(role: PaneRole, step: () => void) {
    this.#trails.leave(role, () => this.at(role), step);
  }

  ahead(role: PaneRole, reach: (placed: Placed) => (() => void) | null): Onward | null {
    return this.#trails.ahead(role, this.at(role), (placed) => placed && reach(placed));
  }

  swap() {
    this.#trails.clear();
    this.#placed = slots((role) => {
      const moved = this.#placed[otherPane(role)];
      return moved && { ...moved, from: otherPane(moved.from) };
    });
  }

  dropObjects(gone: (object: DatabaseObjectRef) => boolean) {
    for (const role of PANE_ROLES) {
      const placed = this.#placed[role];
      if (!placed) continue;
      const opened = openedIn(placed);
      const left = opened.filter((viewing) => viewing.kind !== "object" || !gone(viewing.object));
      if (left.length === opened.length) continue;
      this.#trails.clear();
      const viewing = left.pop();
      this.put(role, viewing ? { ...placed, viewing, under: left } : null);
    }
  }

  changeEnvironment(from: string | null, to: string | null) {
    this.#trails.clear();
    const bound = (placed: Placed | null) => (environmentBound(openedIn(placed)) ? placed : null);
    const back = this.#shelves.get(to ?? "") ?? EMPTY;
    const left = this.#placed;
    this.#shelves.set(from ?? "", slots((role) => bound(left[role])));
    this.#placed = slots((role) => (bound(left[role]) ? null : left[role]) ?? back[role]);
  }
}

export const viewer = new Viewer();
