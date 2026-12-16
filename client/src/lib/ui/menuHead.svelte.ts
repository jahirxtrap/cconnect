import { getContext, setContext, type Snippet } from "svelte";

const KEY = Symbol("menu-head");

export class MenuHead {
  search = $state.raw<Snippet | null>(null);

  show(search: Snippet) {
    if (this.search) return;
    this.search = search;
    return () => {
      this.search = null;
    };
  }
}

export const provideMenuHead = (): MenuHead => setContext(KEY, new MenuHead());

export const menuHead = (): MenuHead => getContext<MenuHead>(KEY);
