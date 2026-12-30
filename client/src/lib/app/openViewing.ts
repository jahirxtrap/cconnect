import { settings, type OpenPlace } from "$lib/data/settings.svelte";
import { can } from "$lib/platform/appWindow";
import { layout } from "$lib/platform/layout.svelte";
import { panes } from "$lib/screens/chat/panes.svelte";
import { otherPane, PANE_ROLES } from "$lib/screens/chat/paneSurface";
import type { PaneRole } from "$lib/screens/chat/tabs.svelte";
import { navigation } from "./navigation.svelte";
import { titleBarCover } from "./titleBarCover.svelte";
import { latest } from "./trails.svelte";
import { sameViewing, viewer, type Placed, type Viewing } from "./viewer.svelte";

export const offersPlaces = () =>
  !layout.mobile && can.split && navigation.route === "/" && !navigation.viewing && !titleBarCover.count;

const place = (role: PaneRole, placed: Placed) => {
  viewer.put(role, placed);
  if (role === "right") panes.borrowRight();
};

const take = (role: PaneRole): Placed | null => {
  const placed = viewer.at(role);
  viewer.put(role, null);
  if (role === "right") panes.returnRight();
  return placed;
};

const follow = (role: PaneRole, inside: Placed, viewing: Viewing) => {
  const under = sameViewing(inside.viewing, viewing) ? inside.under : [...inside.under, inside.viewing];
  viewer.put(role, { ...inside, viewing, under });
};

let aside = false;

export const openAside = (open: () => void) => {
  aside = true;
  try {
    open();
  } finally {
    aside = false;
  }
};

export const openViewing = (viewing: Viewing, picked: OpenPlace | null = null) => {
  if (!offersPlaces()) return navigation.openViewing(viewing);
  const chosen = picked ?? (aside ? "beside" : null);
  const from = panes.focused;
  const inside = viewer.at(from);
  const wanted = chosen ?? (inside ? "over" : settings.openFiles);
  if (wanted === "full") return navigation.openViewing(viewing, from);
  if (inside && wanted === "over") return follow(from, inside, viewing);
  const kept = chosen ? null : viewer.openedFrom(from);
  place(kept ?? (wanted === "beside" ? otherPane(from) : from), { viewing, from, under: [] });
  panes.focus(from);
};

const stepOut = (role: PaneRole) => {
  const placed = viewer.at(role);
  const previous = placed?.under.at(-1);
  if (placed && previous) {
    viewer.put(role, { ...placed, viewing: previous, under: placed.under.slice(0, -1) });
    return;
  }
  take(role);
  panes.focus(placed && panes.shownAt(placed.from) ? placed.from : "center");
};

export const closeViewer = (role: PaneRole) => viewer.leave(role, () => stepOut(role));

export const viewerAhead = () =>
  latest(
    PANE_ROLES.map((role) =>
      viewer.ahead(role, (placed) => {
        if (role !== panes.focused && placed.from !== panes.focused) return null;
        return () => {
          place(role, placed);
          panes.focus(placed.from);
        };
      }),
    ),
  );

export const moveViewer = (role: PaneRole) => {
  const placed = take(role);
  if (!placed) return;
  place(otherPane(role), placed);
  panes.focus(otherPane(role));
};

export const expandViewer = (role: PaneRole) => {
  const placed = viewer.at(role);
  if (placed) navigation.openViewing(placed.viewing, role);
};

export const dockViewing = () => {
  const { viewing, dock } = navigation;
  if (!viewing || !dock) return;
  place(dock, { from: dock, under: [], ...viewer.at(dock), viewing });
  navigation.leaveViewing();
  panes.focus(dock);
};

export const viewerInReach = (): PaneRole | null => {
  const reach = [panes.focused, viewer.openedFrom(panes.focused), ...PANE_ROLES];
  return reach.find((role) => role !== null && panes.shownAt(role) && viewer.at(role)) ?? null;
};
