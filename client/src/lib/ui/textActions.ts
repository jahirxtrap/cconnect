import Camera from "@lucide/svelte/icons/camera";
import Copy from "@lucide/svelte/icons/copy";
import GitFork from "@lucide/svelte/icons/git-fork";
import Reply from "@lucide/svelte/icons/reply";
import Share2 from "@lucide/svelte/icons/share-2";
import Volume2 from "@lucide/svelte/icons/volume-2";
import type { IconSource } from "$lib/ui/icons";

export const TEXT_ACTIONS = ["reply", "fork", "speak", "capture", "share", "copy"] as const;

export type TextAction = (typeof TEXT_ACTIONS)[number];

export const MENU_TEXT_ACTIONS: readonly TextAction[] = ["copy", ...TEXT_ACTIONS.filter((action) => action !== "copy")];

export const TEXT_ACTION_ICONS: Record<TextAction, IconSource> = {
  reply: Reply,
  fork: GitFork,
  speak: Volume2,
  capture: Camera,
  share: Share2,
  copy: Copy,
};

export const MENU_SPEECH = "text-menu";
