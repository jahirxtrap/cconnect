import { ACCENT_SOURCES, type DerivedColor } from "./packs/schema";

export const DYNAMIC_ACCENT = ACCENT_SOURCES.dynamic;

export const THEME_ACCENT = ACCENT_SOURCES.theme;

export const DEFAULT_ACCENT = THEME_ACCENT;

export const channelsOf = (hex: string): [number, number, number] | null => {
  const value = hex.replace("#", "");
  const full = value.length <= 4 ? value.replace(/./g, (c) => c + c) : value;
  const channels = Number.parseInt(full.slice(0, 6), 16);
  if (full.length < 6 || Number.isNaN(channels)) return null;
  return [(channels >> 16) & 255, (channels >> 8) & 255, channels & 255];
};

export const rgbOf = (hex: string): string => (channelsOf(hex) ?? [0, 0, 0]).join(", ");

export const withAlpha = (hex: string, alpha: number): string => {
  const channels = channelsOf(hex);
  return channels ? `rgba(${channels.join(", ")}, ${alpha})` : hex;
};

const HEX_RADIX = 16;
const HEX_DIGITS = 2;

export const blend = (front: string, back: string, alpha: number): string => {
  const top = channelsOf(front);
  const bottom = channelsOf(back);
  if (!top || !bottom) return front;
  const mixed = top.map((channel, index) => Math.round(channel * alpha + bottom[index] * (1 - alpha)));
  return `#${mixed.map((channel) => channel.toString(HEX_RADIX).padStart(HEX_DIGITS, "0")).join("")}`;
};

export const derivedColor = ({ from, alpha }: DerivedColor, colors: Readonly<Record<string, string>>): string | null =>
  colors[from] ? withAlpha(colors[from], alpha) : null;
