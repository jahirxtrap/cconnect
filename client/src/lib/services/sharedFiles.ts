import type { WriteFileOptions } from "@tauri-apps/plugin-fs";
import { blobBase64 } from "$lib/data/base64";
import { downloadName, numberedName, plainFileName } from "$lib/data/paths";
import { transfers, type TransferTurn } from "$lib/data/transfers.svelte";
import { isDesktop, isTauri, openExternal } from "$lib/platform";
import { androidDownloads, trackAndroidDownload, type AndroidDownloadsBridge } from "$lib/platform/androidDownloads";
import { copyText } from "$lib/platform/clipboard";
import { backend } from "./backend.svelte";
import { readFile } from "./mediaSource";
import { HTML_TYPE, pageSandbox } from "./pageSource";
import { fileHeaders } from "./projectFilesApi";

export interface SharedItem {
  url: string;
  name: string;
}

const readTracked = async (response: Response, onProgress: (value: number) => void): Promise<Blob | null> => {
  if (!response.ok) return null;
  const total = Number(response.headers.get("content-length")) || 0;
  if (!response.body || !total) return response.blob();
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    received += value.length;
    onProgress(Math.min(1, received / total));
  }
  return new Blob(chunks as BlobPart[], { type: response.headers.get("content-type") ?? "" });
};

const fetchTracked = (url: string, onProgress: (value: number) => void, signal: AbortSignal): Promise<Blob | null> =>
  readFile(url, (response) => readTracked(response, onProgress), { signal }).catch(() => null);

export const fetchShared = (url: string): Promise<Blob | null> => fetchTracked(url, () => {}, new AbortController().signal);

const TEXT_TYPE = "text/markdown";

const headersJson = (url: string) => JSON.stringify(fileHeaders(url, backend.profileOf(url)));

const writeBlob = async (path: string, blob: Blob, options?: WriteFileOptions) => {
  const { writeFile } = await import("@tauri-apps/plugin-fs");
  await writeFile(path, new Uint8Array(await blob.arrayBuffer()), options);
};

const claimPath = async (folder: string, filename: string): Promise<string> => {
  const { exists, writeFile } = await import("@tauri-apps/plugin-fs");
  const { join } = await import("@tauri-apps/api/path");
  for (let copy = 0; ; copy++) {
    const target = await join(folder, numberedName(filename, copy));
    try {
      await writeFile(target, new Uint8Array(), { createNew: true });
      return target;
    } catch (error) {
      if (!(await exists(target))) throw error;
    }
  }
};

const writeInto = async (folder: string, filename: string, blob: Blob): Promise<string | null> => {
  const name = plainFileName(filename);
  if (!name) return null;
  const target = await claimPath(folder, name);
  try {
    await writeBlob(target, blob);
  } catch (error) {
    const { remove } = await import("@tauri-apps/plugin-fs");
    await remove(target);
    throw error;
  }
  return target;
};

const askSavePath = async (filename: string): Promise<string | null> => {
  const { save } = await import("@tauri-apps/plugin-dialog");
  const target = await save({ defaultPath: filename });
  return typeof target === "string" ? target : null;
};

const saveBlob = async (blob: Blob, filename: string): Promise<string | null> => {
  if (!isTauri) {
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(objectUrl);
    return "";
  }
  try {
    const { downloadDir } = await import("@tauri-apps/api/path");
    return await writeInto(await downloadDir(), filename, blob);
  } catch {
    return null;
  }
};

const savedCall = async (command: string, path: string): Promise<boolean> => {
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<boolean>(command, { path }).catch(() => false);
};

export const dragSaved = async (path: string) => {
  if (isDesktop && path) await savedCall("drag_file", path);
};

export const openSavedFile = async (saved: string): Promise<boolean> => {
  const bridge = androidDownloads();
  return bridge ? bridge.openSaved(saved) : savedCall("saved_open", saved);
};

export const revealSaved = (path: string): Promise<boolean> => savedCall("saved_reveal", path);

type Load = (onProgress: (value: number) => void, signal: AbortSignal) => Promise<Blob | null>;

const fromUrl =
  (url: string): Load =>
  (onProgress, signal) =>
    fetchTracked(url, onProgress, signal);

const fromBlob =
  (blob: Blob): Load =>
  async () =>
    blob;

const saveLoaded = (
  filename: string,
  load: Load,
  url: string,
  write: (blob: Blob) => Promise<string | null>,
  turn: TransferTurn = "now",
) =>
  transfers.download(
    filename,
    async (onProgress, signal, keep) => {
      const blob = await load(onProgress, signal);
      if (!blob) return false;
      const saved = await write(blob);
      if (saved === null) return false;
      const kept = saved || (url ? null : blob);
      if (kept) keep(kept);
      return true;
    },
    url,
    turn,
  );

interface Pickers {
  showSaveFilePicker?: (options: { suggestedName: string }) => Promise<FileSystemFileHandle>;
  showDirectoryPicker?: (options: { mode: "readwrite" }) => Promise<FileSystemDirectoryHandle>;
}

const pickers = () => window as unknown as Pickers;

const pickSaveTarget = async (filename: string): Promise<FileSystemFileHandle | null | undefined> =>
  pickers().showSaveFilePicker?.({ suggestedName: filename }).catch(() => null);

const pickSaveFolder = async (): Promise<FileSystemDirectoryHandle | null | undefined> =>
  pickers().showDirectoryPicker?.({ mode: "readwrite" }).catch(() => null);

const isTaken = (folder: FileSystemDirectoryHandle, name: string): Promise<boolean> =>
  folder.getFileHandle(name).then(
    () => true,
    (error: DOMException) => {
      if (error.name === "NotFoundError") return false;
      if (error.name === "TypeMismatchError") return true;
      throw error;
    },
  );

const claimHandle = async (folder: FileSystemDirectoryHandle, filename: string): Promise<FileSystemFileHandle> => {
  let copy = 0;
  while (await isTaken(folder, numberedName(filename, copy))) copy++;
  return folder.getFileHandle(numberedName(filename, copy), { create: true });
};

const writeHandle = async (handle: FileSystemFileHandle, blob: Blob) => {
  const writable = await handle.createWritable();
  await writable.write(blob);
  await writable.close();
};

const saveLoadedAs = async (filename: string, load: Load, url: string, turn?: TransferTurn): Promise<boolean> => {
  if (isTauri) {
    const target = await askSavePath(filename);
    if (target === null) return false;
    const write = async (blob: Blob) => {
      await writeBlob(target, blob);
      return target;
    };
    return saveLoaded(filename, load, url, write, turn);
  }
  const handle = await pickSaveTarget(filename);
  if (handle === null) return false;
  if (handle === undefined) return saveLoaded(filename, load, url, (blob) => saveBlob(blob, filename), turn);
  const write = async (blob: Blob) => {
    await writeHandle(handle, blob);
    return "";
  };
  return saveLoaded(filename, load, url, write, turn);
};

const androidTransfer = (
  bridge: AndroidDownloadsBridge,
  filename: string,
  url: string,
  start: () => string | Promise<string>,
  turn?: TransferTurn,
) =>
  transfers.download(
    filename,
    async (onProgress, signal, keep) => {
      const id = await start();
      if (!id) return false;
      keep(id);
      return trackAndroidDownload(bridge, id, onProgress, signal);
    },
    url,
    turn,
  );

export const downloadShared = (url: string, filename: string, turn: TransferTurn = "queue") => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, url, () => bridge.enqueue(url, filename, headersJson(url)), turn);
  return saveLoaded(filename, fromUrl(url), url, (blob) => saveBlob(blob, filename), turn);
};

export interface WebFile {
  url: string;
  headers: Record<string, string>;
}

interface DownloadProgress {
  received: number;
  total: number;
}

const downloadInApp = (file: WebFile, filename: string, target: string | null) =>
  transfers.download(
    filename,
    async (onProgress, signal, keep) => {
      const { Channel, invoke } = await import("@tauri-apps/api/core");
      const transfer = crypto.randomUUID();
      const progress = new Channel<DownloadProgress>();
      progress.onmessage = ({ received, total }) => onProgress(total ? received / total : 0);
      signal.addEventListener("abort", () => void invoke("browser_download_cancel", { transfer }).catch(() => undefined));
      const saved = await invoke<string | null>("browser_download", {
        transfer,
        url: file.url,
        headers: file.headers,
        name: filename,
        target,
        onProgress: progress,
      });
      if (saved === null) return null;
      keep(saved);
      return true;
    },
    file.url,
  );

export const saveWebFile = (file: WebFile, filename: string) => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, file.url, () => bridge.enqueue(file.url, filename, JSON.stringify(file.headers)));
  return downloadInApp(file, filename, null);
};

export const saveWebFileAs = async (file: WebFile, filename: string) => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, file.url, () => bridge.saveAs(file.url, filename, JSON.stringify(file.headers)));
  const target = await askSavePath(filename);
  if (target === null) return false;
  return downloadInApp(file, filename, target);
};

export const savePageFile = async (filename: string, start: () => Promise<string | null>) => {
  const bridge = androidDownloads();
  return bridge ? androidTransfer(bridge, filename, "", async () => (await start().catch(() => null)) ?? "") : false;
};

export const saveFileToDownloads = (filename: string, blob: Blob) => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, "", async () => bridge.saveData(filename, await blobBase64(blob)));
  return saveLoaded(filename, fromBlob(blob), "", (data) => saveBlob(data, filename));
};

export const saveSharedAs = (url: string, filename: string, turn: TransferTurn = "queue") => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, url, () => bridge.saveAs(url, filename, headersJson(url)));
  return saveLoadedAs(filename, fromUrl(url), url, turn);
};

export const saveFileAs = (filename: string, blob: Blob) => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, "", async () => bridge.saveDataAs(filename, await blobBase64(blob)));
  return saveLoadedAs(filename, fromBlob(blob), "");
};

export const textBlob = (text: string) => new Blob([text], { type: TEXT_TYPE });

const nativeShare = async (file: File): Promise<boolean> => {
  if (!navigator.canShare?.({ files: [file] })) return false;
  try {
    await navigator.share({ files: [file] });
  } catch {
    return true;
  }
  return true;
};

const shareData = async (filename: string, blob: Blob): Promise<boolean> => {
  const bridge = androidDownloads();
  if (!bridge) return nativeShare(new File([blob], filename, { type: blob.type }));
  bridge.shareData(filename, await blobBase64(blob));
  return true;
};

const shareAsText = async (filename: string, blob: Blob): Promise<boolean> => {
  if (!blob.type.startsWith("text/") || !navigator.share) return false;
  try {
    await navigator.share({ title: filename, text: await blob.text() });
  } catch {
    return true;
  }
  return true;
};

export const shareFile = async (filename: string, blob: Blob) => {
  if (await shareData(filename, blob)) return;
  if (await shareAsText(filename, blob)) return;
  await saveFileToDownloads(filename, blob);
};

export const plainTextSharing = (): boolean =>
  typeof androidDownloads()?.shareText === "function" || typeof navigator.share === "function";

export const sharePlainText = async (text: string) => {
  const bridge = androidDownloads();
  if (bridge?.shareText) {
    bridge.shareText(text);
    return;
  }
  try {
    await navigator.share({ text });
  } catch {
    return;
  }
};

export const downloadAllShared = async (items: SharedItem[]) => {
  await Promise.all(items.map(({ url, name }) => downloadShared(url, name)));
};

type SaveItem = (item: SharedItem) => Promise<unknown>;

const savingWith =
  (write: (name: string, blob: Blob) => Promise<string | null>): SaveItem =>
  ({ url, name }) =>
    saveLoaded(name, fromUrl(url), url, (blob) => write(name, blob), "queue");

const saveIntoAndroidFolder = async (bridge: AndroidDownloadsBridge, items: SharedItem[]) => {
  const folder = bridge.pickFolder();
  const picked = await trackAndroidDownload(bridge, folder, () => undefined, new AbortController().signal);
  if (!picked) return;
  const save: SaveItem = ({ url, name }) =>
    androidTransfer(bridge, name, url, () => bridge.saveInto(folder, url, name, headersJson(url)), "queue");
  await Promise.all(items.map(save));
  bridge.forgetFolder(folder);
};

const intoDesktopFolder = async (): Promise<SaveItem | null> => {
  const { open } = await import("@tauri-apps/plugin-dialog");
  const folder = await open({ directory: true, multiple: false });
  return typeof folder === "string" ? savingWith((name, blob) => writeInto(folder, name, blob)) : null;
};

const intoWebFolder = async (): Promise<SaveItem | null> => {
  const folder = await pickSaveFolder();
  if (folder === undefined) return ({ url, name }) => downloadShared(url, name);
  if (folder === null) return null;
  return savingWith(async (name, blob) => {
    await writeHandle(await claimHandle(folder, downloadName("", "", "", name)), blob);
    return "";
  });
};

export const saveSharedItemsAs = async (items: SharedItem[]) => {
  if (items.length === 1) {
    await saveSharedAs(items[0].url, items[0].name);
    return;
  }
  const bridge = androidDownloads();
  if (bridge) {
    await saveIntoAndroidFolder(bridge, items);
    return;
  }
  const save = await (isTauri ? intoDesktopFolder() : intoWebFolder());
  if (save) await Promise.all(items.map(save));
};

export const shareAllShared = async (items: SharedItem[]) => {
  await copyText(items.map((item) => item.url).join("\n"));
};

export const shareShared = async (url: string, filename: string) => {
  const bridge = androidDownloads();
  if (bridge) {
    await androidTransfer(bridge, filename, url, () => bridge.share(url, filename, headersJson(url)));
    return;
  }
  let blob: Blob | null = null;
  await transfers.download(filename, async (onProgress, signal) => {
    blob = await fetchTracked(url, onProgress, signal);
    return blob !== null;
  });
  const found = blob as Blob | null;
  if (found && (await nativeShare(new File([found], filename, { type: found.type })))) return;
  openExternal(url);
};

const SCRIPTABLE_TYPES = ["text/html", "application/xhtml+xml", "image/svg+xml", "text/xml", "application/xml"];

const externalTab = (filename: string, blob: Blob): string => {
  const content = URL.createObjectURL(blob);
  if (!SCRIPTABLE_TYPES.includes(blob.type.split(";")[0].trim().toLowerCase())) return content;
  const page = document.implementation.createHTMLDocument(filename);
  const frame = page.createElement("iframe");
  frame.src = content;
  frame.setAttribute("style", "position: fixed; inset: 0; width: 100%; height: 100%; border: 0");
  frame.setAttribute("sandbox", pageSandbox);
  page.body.append(frame);
  return URL.createObjectURL(new Blob([`<!doctype html>${page.documentElement.outerHTML}`], { type: HTML_TYPE }));
};

const openData = async (filename: string, blob: Blob): Promise<string | null> => {
  if (!isTauri) {
    window.open(externalTab(filename, blob), "_blank", "noopener");
    return "";
  }
  try {
    const { mkdir, BaseDirectory } = await import("@tauri-apps/plugin-fs");
    const name = plainFileName(filename);
    if (!name) return null;
    const target = `cconnect/${name}`;
    await mkdir("cconnect", { baseDir: BaseDirectory.Temp, recursive: true });
    await writeBlob(target, blob, { baseDir: BaseDirectory.Temp });
    const { tempDir, join } = await import("@tauri-apps/api/path");
    const path = await join(await tempDir(), target);
    return (await openSavedFile(path)) ? path : null;
  } catch {
    return null;
  }
};

export const openSharedExternally = (url: string, filename: string) => {
  const bridge = androidDownloads();
  if (bridge) return androidTransfer(bridge, filename, url, () => bridge.open(url, filename, headersJson(url)));
  return saveLoaded(filename, fromUrl(url), url, async (blob) => {
    const opened = await openData(filename, blob);
    if (opened === null) openExternal(url);
    return opened ?? "";
  });
};

export const openFileExternally = async (filename: string, blob: Blob) => {
  const bridge = androidDownloads();
  if (bridge) bridge.openData(filename, await blobBase64(blob));
  else await openData(filename, blob);
};
