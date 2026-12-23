import { mount, type Component } from "svelte";
import { theme } from "$lib/design/theme.svelte";
import { i18n } from "$lib/i18n/index.svelte";
import { CROP_WINDOW, NOTICE_WINDOW, windowLabel } from "$lib/platform/appWindow";
import { isTauri } from "$lib/platform";
import { companion } from "$lib/platform/companion.svelte";
import { polyfillFieldSizing } from "$lib/platform/fieldSizing";
import { silenceNativeTips } from "$lib/platform/nativeTips";
import { trackPressFeedback } from "$lib/platform/pressFeedback";
import { registerServiceWorker, webApp } from "$lib/platform/pwa.svelte";
import { SECURE_KEYS, secureStore } from "$lib/platform/secureStorage";
import { selectableRoot, selectContents } from "$lib/platform/selection";
import "./app.css";

const inFront = (node: Element) => {
  const { x, y, width, height } = node.getBoundingClientRect();
  if (width === 0 || height === 0) return false;
  return node.contains(document.elementFromPoint(x + width / 2, y + height / 2));
};

const focusedRegion = () => {
  const active = selectableRoot(document.activeElement);
  if (active && inFront(active)) return active;
  const shown = [...document.querySelectorAll(".selectable")].filter(inFront);
  return shown.find((node) => !node.closest("[data-unfocused]")) ?? shown[0] ?? null;
};

document.addEventListener("selectstart", (event) => {
  if (event.target !== document.body) return;
  event.preventDefault();
  const region = focusedRegion();
  if (region) selectContents(region);
});

document.addEventListener("selectionchange", () => {
  const selection = document.getSelection();
  if (!selection || selection.isCollapsed) return;
  if (!selectableRoot(selection.anchorNode)) selection.removeAllRanges();
});

const HELPERS: Record<string, () => Promise<{ default: Component }>> = {
  [CROP_WINDOW]: () => import("$lib/app/CropWindow.svelte"),
  [NOTICE_WINDOW]: () => import("$lib/app/CompanionNotice.svelte"),
};

const helper = isTauri ? HELPERS[windowLabel] : undefined;

if (helper) theme.borrowAccent();
document.documentElement.classList.toggle("see-through", !!helper);
theme.paint();
companion.paint();
polyfillFieldSizing();
trackPressFeedback();
silenceNativeTips();
registerServiceWorker();
webApp.listen();

await Promise.all([secureStore.load(SECURE_KEYS), i18n.load()]);
const { default: Root } = await (helper ? helper() : import("./App.svelte"));

export default mount(Root, { target: document.getElementById("app")! });
