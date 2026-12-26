import { isDesktop, isMobile, systemName } from "./index";

const SIZE = 32;
const MOST = 9;
const FILL = "#c42b1c";
const INK = "#ffffff";

const drawn = async (count: number): Promise<Uint8Array> => {
  const canvas = new OffscreenCanvas(SIZE, SIZE);
  const context = canvas.getContext("2d");
  if (!context) return new Uint8Array();
  context.fillStyle = FILL;
  context.beginPath();
  context.arc(SIZE / 2, SIZE / 2, SIZE / 2, 0, 2 * Math.PI);
  context.fill();
  context.fillStyle = INK;
  context.font = `600 ${count > MOST ? 18 : 22}px system-ui`;
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(count > MOST ? `${MOST}+` : `${count}`, SIZE / 2, SIZE / 2 + 1);
  return new Uint8Array(await (await canvas.convertToBlob({ type: "image/png" })).arrayBuffer());
};

const apply = async (count: number) => {
  if (isMobile) return;
  if (!isDesktop) {
    if (count) await navigator.setAppBadge?.(count);
    else await navigator.clearAppBadge?.();
    return;
  }
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  const current = getCurrentWindow();
  if (systemName() === "windows") await current.setOverlayIcon(count ? await drawn(count) : undefined);
  else await current.setBadgeCount(count || undefined);
};

let shown = Promise.resolve();

export const showBadge = (count: number) => {
  shown = shown.then(() => apply(count)).catch(() => undefined);
};
