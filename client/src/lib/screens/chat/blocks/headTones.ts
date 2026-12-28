import TriangleAlert from "@lucide/svelte/icons/triangle-alert";
import X from "@lucide/svelte/icons/x";
import type { ChatMessage } from "$lib/data/chatModels";
import { WaitingIcon, type IconSource } from "$lib/ui/icons";

/** A button inside a head, its circle clear of the edges and its touch area as tall as the head. */
export const HEAD_BUTTON_CLASS = "relative size-6 after:absolute after:-inset-0.5 [&_svg]:size-(--chat-glyph)";

export interface HeadAction {
  label: string;
  icon: IconSource;
  active: boolean;
  run: () => void;
}

export type HeadTone = "process" | "quiet" | "action" | "warning";

export const HEAD_TONES: Record<HeadTone, { icon: string; label: string; preview: string }> = {
  process: { icon: "text-accent", label: "text-on-surface", preview: "text-on-surface-variant" },
  quiet: { icon: "text-on-surface-variant", label: "text-on-surface-variant", preview: "text-faint" },
  action: { icon: "text-accent", label: "text-accent", preview: "text-on-surface-variant" },
  warning: { icon: "text-orange", label: "text-orange", preview: "text-on-surface-variant" },
};

export type HeadStatus = "failed" | "partial" | "stopped" | "denied" | "waiting";

export const HEAD_STATUS: Record<HeadStatus, { icon: IconSource; color: string; label: string }> = {
  failed: { icon: X, color: "text-red", label: "TOOL_FAILED" },
  partial: { icon: X, color: "text-orange", label: "TOOL_FAILED" },
  stopped: { icon: TriangleAlert, color: "text-orange", label: "INTERRUPTED" },
  denied: { icon: TriangleAlert, color: "text-orange", label: "TOOL_DENIED" },
  waiting: { icon: WaitingIcon, color: "text-faint", label: "STATUS_WAITING" },
};

export const callStatusOf = (call: Pick<ChatMessage, "toolFailed" | "toolBlockedBy" | "toolStopped">): HeadStatus | null => {
  if (call.toolBlockedBy || call.toolStopped === "denied") return "denied";
  if (call.toolStopped) return "stopped";
  return call.toolFailed ? "failed" : null;
};

export const groupStatusOf = (statuses: (HeadStatus | null)[]): HeadStatus | null => {
  const failed = statuses.filter((status) => status === "failed").length;
  if (failed) return failed === statuses.length ? "failed" : "partial";
  return statuses.find((status) => status !== null) ?? null;
};
