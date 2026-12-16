import { i18n, t } from "$lib/i18n/index.svelte";
import type { ImageModelOption } from "$lib/services/capabilitiesApi";
import { line, section, type InfoSection } from "$lib/ui/infoSections";
import type { Drawing, ImageChoice } from "./chatModels";
import { joined } from "./format";

const PIXELS = /^(\d+)\s*[x*×]\s*(\d+)$/i;
const AUTO = "auto";
const SQUARE = "1:1";
const USUAL_SIDE = 1024;
const PRICE_DIGITS = 2;

export const formatPrice = (amount: number): string =>
  new Intl.NumberFormat(i18n.resolved, {
    style: "currency",
    currency: "USD",
    maximumSignificantDigits: PRICE_DIGITS,
  }).format(amount);

const sidesOf = (size: string): [number, number] | null => {
  const found = PIXELS.exec(size);
  return found ? [Number(found[1]), Number(found[2])] : null;
};

const divisor = (one: number, other: number): number => (other ? divisor(other, one % other) : one);

export const sizeLabel = (size: string): string => {
  const sides = sidesOf(size);
  if (!sides) return size === AUTO ? t("IMAGE_SIZE_AUTO") : size.toUpperCase();
  const [width, height] = sides;
  const common = divisor(width, height);
  return `${width / common}:${height / common}`;
};

export const sizeOptions = (model: ImageModelOption) =>
  model.sizes.map((size) => {
    const sides = sidesOf(size);
    return { value: size, label: sizeLabel(size), subtitle: sides ? t("FILE_INFO_DIMENSIONS_VALUE", ...sides) : undefined };
  });

export const modelOptions = (models: ImageModelOption[]) =>
  models.map((model) => ({
    value: model.id,
    label: model.label,
    subtitle:
      joined(
        model.price !== null && t("IMAGE_PRICE", formatPrice(model.price)),
        model.reference && t("IMAGE_TAKES_REFERENCE"),
      ) || undefined,
  }));

const usualSize = (sizes: string[]): string =>
  sizes.find((size) => size === AUTO) ??
  sizes.find((size) => sidesOf(size)?.every((side) => side === USUAL_SIDE)) ??
  sizes.find((size) => size === SQUARE) ??
  sizes[0] ??
  "";

export const choiceOf = (model: ImageModelOption, current: ImageChoice | null): ImageChoice => ({
  model: model.id,
  size: current && model.sizes.includes(current.size) ? current.size : usualSize(model.sizes),
  count: Math.min(current?.count ?? 1, model.count),
});

export const drawingSections = (drawing: Drawing): InfoSection[] =>
  section("IMAGE_GENERATION", [
    line("DESCRIPTION", drawing.prompt),
    line("MODEL", drawing.model),
    line("COST_LABEL", drawing.cost === null ? null : formatPrice(drawing.cost / drawing.files.length)),
  ]);
