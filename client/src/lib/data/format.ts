import { localized } from "$lib/i18n/index.svelte";
import {
  DAYS_PER_YEAR,
  formatNow,
  MILLIS_PER_MINUTE,
  MILLIS_PER_SECOND,
  SECONDS_PER_MINUTE,
  spanIn,
  TIME_SPANS,
  type TimeUnit,
} from "./time";
import { plainFileName } from "./paths";

const BYTES_PER_UNIT = 1024;
const SIZE_UNITS = ["kilobyte", "megabyte", "gigabyte", "terabyte"] as const;

const ARCHIVE_SUFFIXES = [
  ".zip",
  ".7z",
  ".rar",
  ".tar",
  ".tar.gz",
  ".tgz",
  ".tar.bz2",
  ".tbz2",
  ".tar.xz",
  ".txz",
];

export const SEPARATOR = " • ";

const UNSAFE_NAME = /[^\p{L}\p{N}_.-]+/gu;

export const fileSafe = (name: string): string => name.replace(UNSAFE_NAME, "_").replace(/^[._-]+|[._-]+$/g, "");

const twoDigits = (value: number) => String(value).padStart(2, "0");

export const datedName = (base: string, extension: string, at = new Date()): string => {
  const day = `${at.getFullYear()}${twoDigits(at.getMonth() + 1)}${twoDigits(at.getDate())}`;
  const time = `${twoDigits(at.getHours())}${twoDigits(at.getMinutes())}${twoDigits(at.getSeconds())}`;
  return `${fileSafe(base) || "cconnect"}-${day}-${time}.${extension}`;
};

export const joined = (...parts: (string | number | false | null | undefined)[]): string =>
  parts.filter(Boolean).join(SEPARATOR);

const THOUSAND = 1000;
const MILLION = 1_000_000;
const PERCENT = 100;

export const formatTokens = (value: number): string => {
  if (value < THOUSAND) return `${value}`;
  const thousands = Math.round(value / THOUSAND);
  if (thousands < THOUSAND) return `${thousands}K`;
  return `${Math.round(value / (MILLION / 10)) / 10}M`;
};

type MeasureUnit =
  | "millisecond"
  | "second"
  | "minute"
  | "hour"
  | "day"
  | "month"
  | "year"
  | "celsius"
  | "millimeter"
  | "kilobit-per-second"
  | "byte"
  | "kilobyte"
  | "megabyte"
  | "gigabyte"
  | "terabyte";

export const formatUnit = (value: number, unit: MeasureUnit, decimals = 0): string =>
  localized(
    `unit:${unit}:${decimals}`,
    (locale) =>
      new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay: "short", maximumFractionDigits: decimals }),
  ).format(value);

const unitAs = (unitDisplay: "long" | "narrow", unit: MeasureUnit) =>
  localized(`unit-${unitDisplay}:${unit}`, (locale) => new Intl.NumberFormat(locale, { style: "unit", unit, unitDisplay }));

export const formatLongUnit = (value: number, unit: MeasureUnit): string => unitAs("long", unit).format(value);

export const unitName = (unit: MeasureUnit, count: number): string =>
  unitAs("long", unit)
    .formatToParts(count)
    .filter((part) => part.type === "unit")
    .map((part) => part.value)
    .join("") || unit;

const collator = (key: string, options: Intl.CollatorOptions) =>
  localized(`collator:${key}`, (locale) => new Intl.Collator(locale, options));

export const compareText = (a: string, b: string): number => collator("text", { numeric: true }).compare(a, b);

export const compareNames = (a: string, b: string): number =>
  collator("name", { sensitivity: "base", numeric: true }).compare(a, b);

export const slowDuration = (millis: number | null): string | null =>
  millis !== null && millis >= MILLIS_PER_SECOND ? formatDuration(millis) : null;

export const formatDuration = (millis: number): string => {
  if (millis < MILLIS_PER_SECOND) return formatUnit(Math.round(millis), "millisecond");
  if (millis < MILLIS_PER_MINUTE) return formatUnit(millis / MILLIS_PER_SECOND, "second", 1);
  const top = TIME_SPANS.findIndex((span) => millis >= span.millis);
  const major = TIME_SPANS[top];
  const minor = TIME_SPANS[top + 1];
  const whole = formatUnit(Math.floor(millis / major.millis), major.unit);
  const rest = Math.floor((millis % major.millis) / minor.millis);
  return rest > 0 ? `${whole} ${formatUnit(rest, minor.unit)}` : whole;
};

export const formatSeconds = (seconds: number): string => {
  const whole = Math.max(0, Math.floor(seconds));
  return whole < SECONDS_PER_MINUTE ? formatUnit(whole, "second") : formatDuration(whole * MILLIS_PER_SECOND);
};

const SINCE_UNITS: readonly TimeUnit[] = ["year", "day", "hour", "minute"];

export const formatSince = (millis: number, now: number): string => {
  const elapsed = now - millis;
  if (elapsed < MILLIS_PER_MINUTE) return formatNow();
  const { amount, unit } = spanIn(elapsed, SINCE_UNITS, Math.floor);
  return unitAs("narrow", unit).format(amount);
};

export const formatDays = (days: number): string => {
  const years = Math.floor(days / DAYS_PER_YEAR);
  const rest = days % DAYS_PER_YEAR;
  const parts: string[] = [];
  if (years) parts.push(formatLongUnit(years, "year"));
  if (rest || !years) parts.push(formatLongUnit(rest, "day"));
  return parts.join(" ");
};

export const formatList = (items: readonly string[]): string =>
  localized("list", (locale) => new Intl.ListFormat(locale)).format(items);

export const linesOf = (text: string): string[] =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

export const pairsText = (pairs: Record<string, string>): string =>
  Object.entries(pairs)
    .map(([name, value]) => `${name}=${value}`)
    .join("\n");

export const pairsOf = (text: string): Record<string, string> =>
  Object.fromEntries(
    linesOf(text)
      .filter((line) => line.includes("="))
      .map((line) => [line.slice(0, line.indexOf("=")).trim(), line.slice(line.indexOf("=") + 1)]),
  );

const MASK_LENGTH = 12;

export const masked = (length = MASK_LENGTH): string => "•".repeat(Math.min(length, MASK_LENGTH));

export const formatDecimal = (value: number, decimals: number, minimum = decimals): string =>
  localized(
    `decimal:${decimals}:${minimum}`,
    (locale) => new Intl.NumberFormat(locale, { minimumFractionDigits: minimum, maximumFractionDigits: decimals }),
  ).format(value);

export const formatSize = (bytes: number): string => {
  if (bytes < BYTES_PER_UNIT) return formatUnit(bytes, "byte");
  let value = bytes / BYTES_PER_UNIT;
  let unit = 0;
  while (value >= BYTES_PER_UNIT && unit < SIZE_UNITS.length - 1) {
    value /= BYTES_PER_UNIT;
    unit++;
  }
  return formatUnit(value, SIZE_UNITS[unit], 1);
};

export const usageRatio = (used: number, limit: number): number =>
  limit > 0 ? Math.min(1, Math.max(0, used / limit)) : 0;

export const formatPercent = (ratio: number): string => `${Math.round(ratio * PERCENT)}%`;

export const formatCurrency = (amount: number, currency: string): string =>
  localized(`currency:${currency}`, (locale) => new Intl.NumberFormat(locale, { style: "currency", currency })).format(
    amount,
  );

export const formatUsage = (used: number, limit: number, unit: (value: number) => string): string =>
  joined(`${unit(used)} / ${unit(limit)}`, formatPercent(usageRatio(used, limit)));

const REFERENCE_SUFFIX = ".ccref";

export const visibleName = (name: string): string =>
  name.endsWith(REFERENCE_SUFFIX) ? name.slice(0, -REFERENCE_SUFFIX.length) : name;

export const linkedFileName = (url: string): string => {
  const raw = url.split(/[?#]/)[0].split("/").pop() ?? "";
  try {
    return visibleName(plainFileName(decodeURIComponent(raw) || raw));
  } catch {
    return visibleName(plainFileName(raw));
  }
};

export const isArchive = (name: string): boolean => {
  const lower = name.toLowerCase();
  return ARCHIVE_SUFFIXES.some((suffix) => lower.endsWith(suffix));
};
