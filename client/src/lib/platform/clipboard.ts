import { canvasPng } from "$lib/services/imageSize";
import { isDesktop, isTauri } from "./index";
import { tightenSelection } from "./selection";

const nativeCopy = async (text: string): Promise<boolean> => {
  if (!isTauri) return false;
  try {
    const { writeText } = await import("@tauri-apps/plugin-clipboard-manager");
    await writeText(text);
    return true;
  } catch {
    return false;
  }
};

const legacyCopy = (text: string): boolean => {
  const field = document.createElement("textarea");
  field.value = text;
  field.setAttribute("readonly", "");
  field.style.cssText = "position:fixed;top:0;left:0;width:1px;height:1px;opacity:0";
  document.body.appendChild(field);
  field.select();
  const copied = document.execCommand("copy");
  field.remove();
  return copied;
};

export const copyText = async (text: string): Promise<boolean> => {
  if (await nativeCopy(text)) return true;
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return legacyCopy(text);
  }
};

const pngOf = async (image: Blob): Promise<Blob> => {
  if (image.type === "image/png") return image;
  const url = URL.createObjectURL(image);
  try {
    const element = new Image();
    element.src = url;
    await element.decode();
    const canvas = document.createElement("canvas");
    canvas.width = element.naturalWidth;
    canvas.height = element.naturalHeight;
    canvas.getContext("2d")?.drawImage(element, 0, 0);
    return await canvasPng(canvas);
  } finally {
    URL.revokeObjectURL(url);
  }
};

export const canCopyImage =
  isDesktop || (typeof ClipboardItem !== "undefined" && typeof navigator.clipboard?.write === "function");

export const copyImage = async (image: Promise<Blob>): Promise<boolean> => {
  const png = image.then(pngOf);
  try {
    if (isDesktop) {
      const { writeImage } = await import("@tauri-apps/plugin-clipboard-manager");
      await writeImage(new Uint8Array(await (await png).arrayBuffer()));
    } else {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]);
    }
    return true;
  } catch {
    return false;
  }
};

const nativePaste = async (): Promise<string | null> => {
  if (!isTauri) return null;
  try {
    const { readText } = await import("@tauri-apps/plugin-clipboard-manager");
    return await readText();
  } catch {
    return null;
  }
};

export const pasteText = async (): Promise<string> => {
  const native = await nativePaste();
  if (native !== null) return native;
  try {
    return await navigator.clipboard.readText();
  } catch {
    return "";
  }
};

const selectionText = (): string => {
  const field = document.activeElement;
  if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
    return field.value.slice(field.selectionStart ?? 0, field.selectionEnd ?? 0);
  }
  return getSelection()?.toString() ?? "";
};

export const mirrorNativeCopy = () => {
  tightenSelection();
  if (!isDesktop) return;
  const text = selectionText();
  if (text) void nativeCopy(text);
};
