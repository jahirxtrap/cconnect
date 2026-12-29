import { settings } from "./settings.svelte";

const STARTS_OPEN = {
  tailnet: false,
  vpns: true,
  hosts: true,
  keys: false,
  tunnels: true,
  ports: false,
  devices_connected: true,
  devices_saved: true,
  devices_emulators: true,
  tasks_running: true,
  tasks_scheduled: false,
};

export type PaneSectionId = keyof typeof STARTS_OPEN;

const OPENED = "+";
const FOLDED = "-";

const shows = (id: PaneSectionId): boolean => {
  const chosen = settings.paneSections;
  return chosen.includes(OPENED + id) || (STARTS_OPEN[id] && !chosen.includes(FOLDED + id));
};

export const paneSections = {
  shows,

  show(id: PaneSectionId, open: boolean) {
    if (shows(id) === open) return;
    const others = settings.paneSections.filter((item) => item.slice(1) !== id);
    settings.paneSections = [...others, (open ? OPENED : FOLDED) + id];
  },
};
