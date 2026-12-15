import { getCurrentWindow } from "@tauri-apps/api/window";
import type { RightKind } from "$lib/screens/chat/panes.svelte";
import { isMobile, isTauri } from "./index";

export type WindowKind = "main" | "companion";

export type LayoutMode = "adaptive" | "mobile" | "wide";

export interface WindowCapabilities {
  services: boolean;
  routes: boolean;
  split: boolean;
  frame: boolean;
  rail: boolean;
  drawer: boolean;
  visibility: boolean;
  maximize: boolean;
  pinned: boolean;
  returns: boolean;
  layout: LayoutMode;
  views: readonly RightKind[] | null;
}

export const COMPANION_WINDOW = "companion";

const COMPANION_VIEWS: readonly RightKind[] = ["shared", "claude", "monitor", "terminal", "notes", "mods"];

const CAPABILITIES: Record<WindowKind, WindowCapabilities> = {
  main: {
    services: true,
    routes: true,
    split: true,
    frame: true,
    rail: false,
    drawer: false,
    visibility: true,
    maximize: true,
    pinned: false,
    returns: false,
    layout: "adaptive",
    views: null,
  },
  companion: {
    services: false,
    routes: false,
    split: false,
    frame: false,
    rail: !isMobile,
    drawer: true,
    visibility: false,
    maximize: false,
    pinned: true,
    returns: isTauri,
    layout: isMobile ? "mobile" : "wide",
    views: isMobile ? [] : COMPANION_VIEWS,
  },
};

export const windowKind: WindowKind = (isTauri ? getCurrentWindow().label : window.name) === COMPANION_WINDOW ? "companion" : "main";

export const can: WindowCapabilities = CAPABILITIES[windowKind];

export const windowScope = windowKind === "main" ? "" : `${windowKind}:`;

if (windowKind !== "main") document.documentElement.dataset[windowKind] = "";
