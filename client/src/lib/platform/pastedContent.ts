import { untrack } from "svelte";
import { decodeBase64 } from "$lib/data/base64";
import { carryFiles, pastedName, uniqueName } from "$lib/data/pastedFile";
import { plainName } from "$lib/data/paths";
import { t } from "$lib/i18n/index.svelte";
import { isDesktop, systemName } from "$lib/platform";
import { DeviceFile, fetchedFile, type LocalFile } from "$lib/platform/deviceFile";
import { canvasPng } from "$lib/services/imageSize";
import { floatNotice } from "$lib/ui/floatNotice.svelte";

const PASTED_IMAGE = "image.png";
const PNG_TYPE = "image/png";

type NativeFile = { name: string; mime: string } & (
  | { data: string }
  | { url: string }
  | { url: string; id: string; size: number }
);

interface NativeContent {
  text: string;
  files: NativeFile[];
}

export interface SharedContent {
  text: string;
  files: LocalFile[];
}

type Host = {
  __cconnectPaste?: (payload: string) => void;
  __cconnectShare?: (payload: string, opened?: boolean) => void;
  __cconnectClipboard?: (payload: string) => void;
  AndroidClipboard?: { read: () => void };
};

type Route = (files: LocalFile[]) => Promise<LocalFile[]>;

type Receiver = (content: SharedContent) => boolean;

const OPENED_EVENT = "opened-files";

const fileOf = async (item: NativeFile): Promise<LocalFile> => {
  const name = plainName(item.name, uniqueName("pasted", "bin"));
  if ("data" in item) return new File([decodeBase64(item.data)], name, { type: item.mime });
  if ("id" in item) return DeviceFile.received(name, item.mime, item.size, { id: item.id, url: item.url });
  return fetchedFile(item.url, name, item.mime);
};

const decoded = async (items: NativeFile[]): Promise<LocalFile[]> => {
  const read = await Promise.allSettled(items.map(fileOf));
  if (read.some((item) => item.status === "rejected")) floatNotice.tell(t("ACTION_FAILED"));
  return read.flatMap((item) => (item.status === "fulfilled" ? [item.value] : []));
};

let attach: ((files: LocalFile[]) => void) | null = null;
let receiver: Receiver | null = null;
let waiting: SharedContent[] = [];

const settle = () => {
  waiting = waiting.filter((content) => !receiver?.(content));
};

export const listenNativeContent = (route: Route | null, onArrive: () => void) => {
  const hand = (files: LocalFile[], text = "") => {
    if (!files.length && !text) return;
    waiting = [...waiting, { files, text }];
    onArrive();
    settle();
  };
  const host = window as unknown as Host;
  host.__cconnectPaste = (payload) => {
    const place = attach;
    if (place) void decoded(JSON.parse(payload) as NativeFile[]).then(place);
  };
  host.__cconnectShare = async (payload, opened = false) => {
    const { text, files } = JSON.parse(payload) as NativeContent;
    const read = await decoded(files);
    if (opened && route) hand(await route(read));
    else hand(read, text);
  };
  if (isDesktop && route) void openedOnDesktop(route, hand);
};

const openedOnDesktop = async (route: Route, hand: (files: LocalFile[]) => void) => {
  const [{ invoke }, { listen }] = await Promise.all([import("@tauri-apps/api/core"), import("@tauri-apps/api/event")]);
  const take = async () => hand(await route(await decoded(await invoke<NativeFile[]>("opened_files"))));
  await listen(OPENED_EVENT, () => void take());
  await take();
};

const pluginImage = async (): Promise<LocalFile[]> => {
  const { readImage } = await import("@tauri-apps/plugin-clipboard-manager");
  const image = await readImage();
  const [{ width, height }, rgba] = await Promise.all([image.size(), image.rgba()]);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  canvas.getContext("2d")?.putImageData(new ImageData(new Uint8ClampedArray(rgba), width, height), 0, 0);
  return [pastedName(new File([await canvasPng(canvas)], PASTED_IMAGE, { type: PNG_TYPE }))];
};

export const clipboardImages = async (): Promise<LocalFile[]> => {
  if (!isDesktop) return [];
  try {
    if (systemName() !== "linux") return await pluginImage();
    const { invoke } = await import("@tauri-apps/api/core");
    return (await decoded(await invoke<NativeFile[]>("clipboard_image"))).map(pastedName);
  } catch {
    return [];
  }
};

const heldTransfer = async (payload: string): Promise<DataTransfer> => {
  const held = JSON.parse(payload) as NativeContent;
  const data = new DataTransfer();
  if (held.text) data.setData("text/plain", held.text);
  carryFiles(data, await decoded(held.files));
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
  host.__cconnectClipboard = (payload) => {
    const paste = asked.shift();
    if (paste) void heldTransfer(payload).then(paste);
  };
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

export const onNativePaste = (handler: (files: LocalFile[]) => void): (() => void) => {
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
