import { tick } from "svelte";
import { desktop } from "$lib/platform/desktop.svelte";
import { holdRefresh, loads } from "./inflight";

type Load = () => Promise<unknown>;

const sectionLoads: Load = () => tick().then(() => loads.settled());

export class Refresh {
  tick = $state(0);
  running = $state(false);
  #load: Load;

  constructor(load: Load = sectionLoads) {
    this.#load = load;
  }

  run = async () => {
    if (this.running) return;
    this.running = true;
    this.tick++;
    await holdRefresh(this.#load());
    this.running = false;
  };
}

export const followRefresh = (refresh: Refresh, when: () => boolean = () => true) => {
  let seen = desktop.refreshTick;

  $effect(() => {
    if (desktop.refreshTick === seen) return;
    seen = desktop.refreshTick;
    if (when()) void refresh.run();
  });
};

export const useRefresh = (load?: Load, when?: () => boolean) => {
  const refresh = new Refresh(load);
  followRefresh(refresh, when);
  return refresh;
};
