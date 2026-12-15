import { mount } from "svelte";
import { theme } from "$lib/design/theme.svelte";
import { i18n } from "$lib/i18n/index.svelte";
import { polyfillFieldSizing } from "$lib/platform/fieldSizing";
import { trackPressFeedback } from "$lib/platform/pressFeedback";
import { registerServiceWorker, webApp } from "$lib/platform/pwa.svelte";
import { cropWindow } from "$lib/platform/screenCapture.svelte";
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

if (cropWindow) theme.borrowAccent();
theme.paint();
polyfillFieldSizing();
trackPressFeedback();
registerServiceWorker();
webApp.listen();

await Promise.all([secureStore.load(SECURE_KEYS), i18n.load()]);
const { default: Root } = await (cropWindow ? import("$lib/app/CropWindow.svelte") : import("./App.svelte"));

export default mount(Root, { target: document.getElementById("app")! });
