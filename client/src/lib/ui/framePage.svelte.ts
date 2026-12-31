import { shortcuts, type ShortcutScope } from "$lib/platform/shortcuts.svelte";
import { pageZoom } from "./pageZoom.svelte";

const CHANNEL = "cconnect-frame";
const SCOPES: ShortcutScope[] = ["preview", "global"];

interface FrameMessage {
  shown?: unknown;
  pinch?: unknown;
  keys?: unknown;
}

export const zoomedFrameName = () => JSON.stringify({ [CHANNEL]: { zoom: pageZoom.value } });

export const framePage = (zoomable: boolean) => (node: HTMLIFrameElement) => {
  if (!zoomable) return;
  const send = () => {
    const keys = shortcuts.presses(SCOPES);
    node.contentWindow?.postMessage({ [CHANNEL]: { zoom: pageZoom.value, keys } }, "*");
  };

  const onMessage = (event: MessageEvent) => {
    if (event.source !== node.contentWindow) return;
    const message = (event.data as Record<string, FrameMessage> | null)?.[CHANNEL];
    if (!message) return;
    if (message.shown) send();
    if (typeof message.pinch === "number") pageZoom.wheel(message.pinch);
    if (typeof message.keys === "string") shortcuts.dispatch(message.keys, SCOPES);
  };

  $effect(send);
  window.addEventListener("message", onMessage);
  return () => window.removeEventListener("message", onMessage);
};
