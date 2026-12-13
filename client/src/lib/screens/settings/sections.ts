import History from "@lucide/svelte/icons/history";
import Info from "@lucide/svelte/icons/info";
import MonitorSmartphone from "@lucide/svelte/icons/monitor-smartphone";
import Paintbrush from "@lucide/svelte/icons/paintbrush";
import PanelsTopLeft from "@lucide/svelte/icons/panels-top-left";
import Server from "@lucide/svelte/icons/server";
import Settings from "@lucide/svelte/icons/settings";
import ClaudeIcon from "$lib/ui/ClaudeIcon.svelte";

export const SETTINGS_SECTIONS = [
  { id: "general", label: "SETTINGS_GENERAL", icon: Settings },
  { id: "personalization", label: "SETTINGS_PERSONALIZATION", icon: Paintbrush },
  { id: "interface", label: "SETTINGS_INTERFACE", icon: PanelsTopLeft },
  { id: "device", label: "SETTINGS_DEVICE", icon: MonitorSmartphone },
  { id: "server", label: "SETTINGS_SERVER", icon: Server },
  { id: "claude", label: "CLAUDE", icon: ClaudeIcon },
  { id: "recovery", label: "SETTINGS_RECOVERY", icon: History },
  { id: "about", label: "ABOUT", icon: Info },
] as const;

export type SettingsSection = (typeof SETTINGS_SECTIONS)[number]["id"];

export const isSettingsSection = (value: string | null): value is SettingsSection =>
  SETTINGS_SECTIONS.some((section) => section.id === value);
