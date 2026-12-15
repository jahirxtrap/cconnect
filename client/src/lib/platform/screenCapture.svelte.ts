import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { decodeBase64 } from "$lib/data/base64";
import { uniqueName } from "$lib/data/pastedFile";
import { theme } from "$lib/design/theme.svelte";
import { t } from "$lib/i18n/index.svelte";
import { isDesktop, isMobile, isTauri } from "./index";

export const CROP_WINDOW = "crop";

const PNG = "image/png";

interface AndroidHost {
  AndroidScreen?: { capture(label: string): void };
  __cconnectScreen?: (shot: { data?: string } | null) => void;
}

const android = window as unknown as AndroidHost;

const webCapture = !isTauri && !isMobile && !!navigator.mediaDevices?.getDisplayMedia;

export const screenCapture = isDesktop || !!android.AndroidScreen || webCapture;

export const cropWindow = isTauri && getCurrentWindow().label === CROP_WINDOW;

export interface CropArea {
  x: number;
  y: number;
  width: number;
  height: number;
}

class WebCrop {
  source = $state<string | null>(null);
  #answer: ((area: CropArea | null) => void) | null = null;

  ask(source: string) {
    this.source = source;
    return new Promise<CropArea | null>((resolve) => (this.#answer = resolve));
  }

  pick(area: CropArea | null) {
    this.#answer?.(area);
    this.#answer = null;
    this.source = null;
  }
}

export const webCrop = new WebCrop();

interface CaptureFocus {
  setFocusBehavior(behavior: "focus-captured-surface" | "no-focus-change"): void;
}

const Controller = (window as unknown as { CaptureController?: new () => CaptureFocus }).CaptureController;

const screenshotFile = (bytes: BlobPart) => new File([bytes], uniqueName("screenshot", "png"), { type: PNG });

const androidGrab = async (): Promise<ImageBitmap | null> => {
  const shot = await new Promise<{ data?: string } | null>((resolve) => {
    android.__cconnectScreen = resolve;
    android.AndroidScreen!.capture(t("SCREEN_CAPTURE"));
  });
  if (!shot) return null;
  if (!shot.data) throw new Error("no screenshot");
  return createImageBitmap(new Blob([decodeBase64(shot.data)], { type: PNG }));
};

const webGrab = async (): Promise<ImageBitmap | null> => {
  const controller = Controller ? new Controller() : undefined;
  controller?.setFocusBehavior("no-focus-change");
  const options: DisplayMediaStreamOptions & { controller?: CaptureFocus } = { video: true, audio: false, controller };
  const stream = await navigator.mediaDevices.getDisplayMedia(options).catch(() => null);
  if (!stream) return null;
  try {
    const video = document.createElement("video");
    video.muted = true;
    video.srcObject = stream;
    await video.play();
    return await createImageBitmap(video);
  } finally {
    for (const track of stream.getTracks()) track.stop();
  }
};

const pngOf = (bitmap: ImageBitmap, area: CropArea = { x: 0, y: 0, width: 1, height: 1 }) => {
  const width = Math.max(1, Math.round(area.width * bitmap.width));
  const height = Math.max(1, Math.round(area.height * bitmap.height));
  const canvas = new OffscreenCanvas(width, height);
  canvas.getContext("2d")!.drawImage(bitmap, area.x * bitmap.width, area.y * bitmap.height, width, height, 0, 0, width, height);
  return canvas.convertToBlob({ type: PNG });
};

const captureInPage = async (crop: boolean): Promise<File | null> => {
  const bitmap = await (android.AndroidScreen ? androidGrab() : webGrab());
  if (!bitmap) return null;
  if (!crop) return screenshotFile(await pngOf(bitmap));
  const preview = URL.createObjectURL(await pngOf(bitmap));
  const area = await webCrop.ask(preview);
  URL.revokeObjectURL(preview);
  return area && screenshotFile(await pngOf(bitmap, area));
};

export const captureScreen = async (crop: boolean): Promise<File | null> => {
  if (!isDesktop) return captureInPage(crop);
  theme.lendAccent();
  const bytes = await invoke<ArrayBuffer>(crop ? "screen_crop" : "screen_capture");
  return bytes.byteLength ? screenshotFile(bytes) : null;
};

export const cropSource = async () => URL.createObjectURL(new Blob([await invoke<ArrayBuffer>("screen_crop_source")], { type: PNG }));

export const cropReady = () => invoke("screen_crop_ready");

export const cropFinish = (area: CropArea | null) => invoke("screen_crop_finish", { area });
