import Columns2 from "@lucide/svelte/icons/columns-2";
import Layers2 from "@lucide/svelte/icons/layers-2";
import Maximize2 from "@lucide/svelte/icons/maximize-2";
import type { OpenPlace } from "$lib/data/settings.svelte";
import type { IconSource } from "./icons";

export const OPEN_PLACE_LOOK: Record<OpenPlace, { label: string; icon: IconSource }> = {
  beside: { label: "OPEN_BESIDE", icon: Columns2 },
  over: { label: "OPEN_OVER", icon: Layers2 },
  full: { label: "FULL_SCREEN", icon: Maximize2 },
};
