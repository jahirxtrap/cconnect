import { getCurrentWindow } from "@tauri-apps/api/window";
import type { RightKind } from "$lib/screens/chat/panes.svelte";
import { isDesktop, isMobile, isTauri } from "./index";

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
  collapse: boolean;
  capture: boolean;
  quickChat: boolean;
  pinned: boolean;
  returns: boolean;
  layout: LayoutMode;
  views: readonly RightKind[] | null;
}

export const COMPANION_WINDOW = "companion";

export const NOTICE_WINDOW = "companion-notice";

export const CROP_WINDOW = "crop";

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
    collapse: false,
    capture: false,
    quickChat: true,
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
    collapse: isDesktop,
    capture: true,
    quickChat: false,
    pinned: true,
    returns: isTauri,
    layout: isMobile ? "mobile" : "wide",
    views: isMobile ? [] : COMPANION_VIEWS,
  },
};

export const windowLabel = isTauri ? getCurrentWindow().label : window.name;

export const windowKind: WindowKind = windowLabel === COMPANION_WINDOW ? "companion" : "main";

export const can: WindowCapabilities = CAPABILITIES[windowKind];

export const windowScope = windowKind === "main" ? "" : `${windowKind}:`;

if (windowKind !== "main") document.documentElement.dataset[windowKind] = "";
