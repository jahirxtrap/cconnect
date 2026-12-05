import FastForward from "@lucide/svelte/icons/fast-forward";
import FilePen from "@lucide/svelte/icons/file-pen";
import Lightbulb from "@lucide/svelte/icons/lightbulb";
import Repeat from "@lucide/svelte/icons/repeat";
import Shield from "@lucide/svelte/icons/shield";
import Skull from "@lucide/svelte/icons/skull";
import Zap from "@lucide/svelte/icons/zap";
import type { IconSource } from "$lib/ui/icons";

export interface PermissionStyle {
  icon: IconSource;
  tone: string;
  warning?: string;
}

const STYLES: Record<string, PermissionStyle> = {
  acceptEdits: { icon: FilePen, tone: "text-green" },
  plan: { icon: Lightbulb, tone: "text-blue" },
  bypassPermissions: { icon: Zap, tone: "text-red" },
  yolo: { icon: Skull, tone: "text-purple", warning: "PERMISSION_YOLO_CONFIRM" },
  dontAsk: { icon: FastForward, tone: "text-orange" },
  auto: { icon: Repeat, tone: "text-cyan" },
};

export const permissionStyle = (mode: string): PermissionStyle =>
  STYLES[mode] ?? { icon: Shield, tone: "text-gray" };

export const permissionWarning = (next: string, current: string): string | null =>
  next === current ? null : (STYLES[next]?.warning ?? null);
