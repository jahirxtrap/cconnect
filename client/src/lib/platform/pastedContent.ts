import { untrack } from "svelte";
import { decodeBase64 } from "$lib/data/base64";
import { pastedName } from "$lib/data/pastedFile";
import { isDesktop, systemName } from "$lib/platform";
import { canvasPng } from "$lib/services/imageSize";

const PASTED_IMAGE = "image.png";
const PNG_TYPE = "image/png";

interface NativeFile {
  name: string;
  mime: string;
  data: string;
}

interface NativeContent {
  text: string;
  files: NativeFile[];
}

export interface SharedContent {
  text: string;
  files: File[];
}

type Host = {
  __cconnectPaste?: (payload: string) => void;
  __cconnectShare?: (payload: string, opened?: boolean) => void;
  __cconnectClipboard?: (payload: string) => void;
  AndroidClipboard?: { read: () => void };
};

type Route = (files: File[]) => Promise<File[]>;

type Receiver = (content: SharedContent) => boolean;

const OPENED_EVENT = "opened-files";

const decoded = (items: NativeFile[]): File[] =>
  items.map((item) => new File([decodeBase64(item.data)], item.name, { type: item.mime }));

let attach: ((files: File[]) => void) | null = null;
let receiver: Receiver | null = null;
let waiting: SharedContent[] = [];

const settle = () => {
  waiting = waiting.filter((content) => !receiver?.(content));
};

export const listenNativeContent = (route: Route | null, onArrive: () => void) => {
  const hand = (files: File[], text = "") => {
    if (!files.length && !text) return;
    waiting = [...waiting, { files, text }];
    onArrive();
    settle();
  };
  const host = window as unknown as Host;
  host.__cconnectPaste = (payload) => attach?.(decoded(JSON.parse(payload) as NativeFile[]));
  host.__cconnectShare = (payload, opened = false) => {
    const { text, files } = JSON.parse(payload) as NativeContent;
    if (opened && route) void route(decoded(files)).then(hand);
    else hand(decoded(files), text);
  };
  if (isDesktop && route) void openedOnDesktop(route, hand);
};

const openedOnDesktop = async (route: Route, hand: (files: File[]) => void) => {
  const [{ invoke }, { listen }] = await Promise.all([import("@tauri-apps/api/core"), import("@tauri-apps/api/event")]);
  const take = async () => hand(await route(decoded(await invoke<NativeFile[]>("opened_files"))));
  await listen(OPENED_EVENT, () => void take());
  await take();
};

const pluginImage = async (): Promise<File[]> => {
  const { readImage } = await import("@tauri-apps/plugin-clipboard-manager");
  const image = await readImage();
  const [{ width, height }, rgba] = await Promise.all([image.size(), image.rgba()]);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  canvas.getContext("2d")?.putImageData(new ImageData(new Uint8ClampedArray(rgba), width, height), 0, 0);
  return [pastedName(new File([await canvasPng(canvas)], PASTED_IMAGE, { type: PNG_TYPE }))];
};

export const clipboardImages = async (): Promise<File[]> => {
  if (!isDesktop) return [];
  try {
    if (systemName() !== "linux") return await pluginImage();
    const { invoke } = await import("@tauri-apps/api/core");
    return decoded(await invoke<NativeFile[]>("clipboard_image")).map(pastedName);
  } catch {
    return [];
  }
};

const heldTransfer = (payload: string): DataTransfer => {
  const held = JSON.parse(payload) as NativeContent;
  const data = new DataTransfer();
  if (held.text) data.setData("text/plain", held.text);
  for (const file of decoded(held.files)) data.items.add(file);
  return data;
};

const editing = (target: EventTarget | null): boolean =>
  target instanceof HTMLTextAreaElement ||
  (target instanceof HTMLInputElement && !target.readOnly) ||
  (target instanceof HTMLElement && target.isContentEditable);

const replay = (target: EventTarget, held: DataTransfer) => {
  const replayed = new ClipboardEvent("paste", { clipboardData: held, bubbles: true, cancelable: true, composed: true });
  let unhandled = false;
  const reached = (event: Event) => (unhandled = event === replayed && !event.defaultPrevented);
  window.addEventListener("paste", reached);
  target.dispatchEvent(replayed);
  window.removeEventListener("paste", reached);
  const text = held.getData("text/plain");
  if (unhandled && text && editing(document.activeElement)) document.execCommand("insertText", false, text);
};

export const followSystemClipboard = () => {
  if (systemName() !== "android") return;
  const host = window as unknown as Host;
  const asked: ((held: DataTransfer) => void)[] = [];
  host.__cconnectClipboard = (payload) => asked.shift()?.(heldTransfer(payload));
  window.addEventListener(
    "paste",
    (event) => {
      if (!event.isTrusted || !host.AndroidClipboard) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      const target = event.target ?? window;
      asked.push((held) => replay(target, held));
      host.AndroidClipboard.read();
    },
    true,
  );
};

export const onNativePaste = (handler: (files: File[]) => void): (() => void) => {
  attach = handler;
  return () => {
    if (attach === handler) attach = null;
  };
};

export const onSharedContent = (next: Receiver): (() => void) => {
  receiver = next;
  untrack(settle);
  return () => {
    if (receiver === next) receiver = null;
  };
};
