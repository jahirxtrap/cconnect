import { isInstallLink } from "$lib/data/installRequest";
import { isTauri } from "$lib/platform";
import { EXTERNAL_LINK, openWebLink } from "./webLink";

const STRAY_EVENT = "stray-link";

const leaves = (event: NavigateEvent) =>
  event.cancelable && event.downloadRequest === null && new URL(event.destination.url).origin !== window.location.origin;

const inDocumentFrame = () => {
  const focused = document.activeElement;
  return focused instanceof HTMLIFrameElement && !focused.hasAttribute("sandbox");
};

class OutsideLinks {
  asked = $state<string | null>(null);

  readonly offer = (url: string) => {
    if (EXTERNAL_LINK.test(url) || isInstallLink(url)) openWebLink(url, false, (link) => (this.asked = link));
  };

  readonly holdClick = (event: MouseEvent) => {
    const link = event.defaultPrevented || !(event.target instanceof Element) ? null : event.target.closest("a[href]");
    if (!link || link.hasAttribute("download")) return;
    event.preventDefault();
    this.offer(link.getAttribute("href") ?? "");
  };

  readonly #holdNavigation = (event: NavigateEvent) => {
    if (!leaves(event)) return;
    event.preventDefault();
    this.offer(event.destination.url);
  };

  watch() {
    (window.navigation as Navigation | undefined)?.addEventListener("navigate", this.#holdNavigation);
    if (!isTauri) return;
    void import("@tauri-apps/api/webview").then(({ getCurrentWebview }) =>
      getCurrentWebview().listen<string>(STRAY_EVENT, ({ payload }) => inDocumentFrame() && this.offer(payload)),
    );
  }
}

export const outsideLinks = new OutsideLinks();
