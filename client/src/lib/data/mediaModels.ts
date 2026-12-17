import { i18n, t } from "$lib/i18n/index.svelte";
import type { MediaModelOption, MediaOption } from "$lib/services/capabilitiesApi";
import { line, section, type InfoSection } from "$lib/ui/infoSections";
import type { Generated, MediaChoice, MediaKind } from "./chatModels";
import { joined } from "./format";

const PIXELS = /^(\d+)\s*[x*×]\s*(\d+)$/i;
const AUTO = "auto";
const SQUARE = "1:1";
const WIDE = "16:9";
const USUAL_SIDE = 1024;
const PRICE_DIGITS = 2;

export const SIZE = "size";
export const COUNT = "count";
const ASPECT_RATIO = "aspect_ratio";
const DURATION = "duration";

export const OPTION_LABELS: Record<string, string> = {
  [SIZE]: "GENERATE_SIZE",
  [COUNT]: "GENERATE_COUNT",
  [ASPECT_RATIO]: "GENERATE_ASPECT_RATIO",
  resolution: "GENERATE_RESOLUTION",
  [DURATION]: "GENERATE_DURATION",
  voice: "GENERATE_VOICE",
};

export const KIND_LABELS: Record<MediaKind, string> = { image: "MODEL_IMAGE", video: "MODEL_VIDEO", audio: "MODEL_AUDIO" };

export const KIND_PROMPTS: Record<MediaKind, string> = { image: "IMAGE_DESCRIBE", video: "VIDEO_DESCRIBE", audio: "AUDIO_DESCRIBE" };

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

const sizeLabel = (size: string): string => {
  const sides = sidesOf(size);
  if (!sides) return size === AUTO ? t("GENERATE_SIZE_AUTO") : size.toUpperCase();
  const [width, height] = sides;
  const common = divisor(width, height);
  return `${width / common}:${height / common}`;
};

export const valueLabel = (name: string, value: string): string =>
  name === SIZE ? sizeLabel(value) : name === DURATION ? t("GENERATE_SECONDS", value) : value;

export const shownOptions = (model: MediaModelOption): MediaOption[] =>
  model.options.filter((option) => option.name in OPTION_LABELS && option.values.length > 1);

export const valueOptions = ({ name, values }: MediaOption) =>
  values.map((value) => {
    const sides = name === SIZE ? sidesOf(value) : null;
    return { value, label: valueLabel(name, value), subtitle: sides ? t("FILE_INFO_DIMENSIONS_VALUE", ...sides) : undefined };
  });

export const modelOptions = (models: MediaModelOption[]) =>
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
  sizes[0];

const usualValue = ({ name, values }: MediaOption): string =>
  name === SIZE ? usualSize(values) : name === ASPECT_RATIO && values.includes(WIDE) ? WIDE : values[0];

export const choiceOf = (kind: MediaKind, model: MediaModelOption, current: MediaChoice | null): MediaChoice => ({
  kind,
  model: model.id,
  options: Object.fromEntries(
    model.options
      .filter((option) => option.values.length)
      .map((option) => {
        const kept = current?.options[option.name];
        return [option.name, kept !== undefined && option.values.includes(kept) ? kept : usualValue(option)];
      }),
  ),
});

export const generatedSections = (generated: Generated): InfoSection[] =>
  section("GENERATE_SECTION", [
    line("DESCRIPTION", generated.prompt),
    line("MODEL", generated.model),
    line("COST_LABEL", generated.cost === null ? null : formatPrice(generated.cost / generated.files.length)),
  ]);
