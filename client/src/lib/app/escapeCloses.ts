import { dismissOpen } from "./dismissStack";
import { navigation } from "./navigation.svelte";

export const escapeCloses = (event: KeyboardEvent) => event.key === "Escape" && (navigation.viewing !== null || dismissOpen());
