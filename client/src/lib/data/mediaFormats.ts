import mediaFormats from "../../../../backend/core/media/formats.json";
import { extensionOf } from "./paths";

export type MediaKind = keyof typeof mediaFormats;

export const mediaExtensions = (kind: MediaKind): string[] => Object.values(mediaFormats[kind]).flat();

const RENDERED_IMAGES = new Set(mediaFormats.image.rendered);
const CONVERTED_MEDIA = new Set([...mediaFormats.video.converted, ...mediaFormats.audio.converted]);

export const needsRendering = (filename: string): boolean => RENDERED_IMAGES.has(extensionOf(filename));

export const needsConversion = (filename: string): boolean => CONVERTED_MEDIA.has(extensionOf(filename));
