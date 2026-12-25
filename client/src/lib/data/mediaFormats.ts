import mediaFormats from "../../../../backend/core/media/formats.json";
import { extensionOf } from "./paths";

export type MediaKind = keyof typeof mediaFormats;

export const mediaExtensions = (kind: MediaKind): string[] => Object.values(mediaFormats[kind]).flat();

const NATIVE_IMAGES = new Set(mediaFormats.image.native);
const RAW_IMAGES = new Set(mediaFormats.image.raw);
const UNPACKED_IMAGES = new Set(mediaFormats.image.unpacked);
const CONVERTED_MEDIA = new Set([...mediaFormats.video.converted, ...mediaFormats.audio.converted]);

export const isRawImage = (filename: string): boolean => RAW_IMAGES.has(extensionOf(filename));

/** Whether the app itself unpacks this picture, which no server renders. */
export const needsUnpacking = (filename: string): boolean => UNPACKED_IMAGES.has(extensionOf(filename));

/** Whether the server has to say how this picture is drawn, as its name is not one the webview draws. */
export const needsRendering = (filename: string): boolean =>
  !NATIVE_IMAGES.has(extensionOf(filename)) && !needsUnpacking(filename);

export const needsConversion = (filename: string): boolean => CONVERTED_MEDIA.has(extensionOf(filename));
