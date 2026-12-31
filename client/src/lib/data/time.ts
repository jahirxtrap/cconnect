import { localized } from "$lib/i18n/index.svelte";

const dates = (key: string, options: Intl.DateTimeFormatOptions) =>
  localized(`date:${key}`, (locale) => new Intl.DateTimeFormat(locale, options));

export const formatClock = (millis: number): string => dates("clock", { timeStyle: "short" }).format(millis);

export const formatLogTime = (millis: number): string =>
  dates("log", { hour: "numeric", minute: "numeric", second: "numeric", hour12: false }).format(millis);

export const formatDateShort = (millis: number): string =>
  dates("short", { year: "2-digit", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }).format(millis);

export const formatDay = (millis: number): string => dates("day", { dateStyle: "medium" }).format(millis);

export const formatDayShort = (millis: number): string =>
  new Date(millis).getFullYear() === new Date().getFullYear()
    ? dates("monthday", { day: "numeric", month: "short" }).format(millis)
    : formatDay(millis);

export const formatDateTime = (millis: number): string =>
  dates("datetime", { dateStyle: "medium", timeStyle: "short" }).format(millis);

export const MILLIS_PER_SECOND = 1000;
export const SECONDS_PER_MINUTE = 60;
export const SECONDS_PER_HOUR = 3_600;
const SECONDS_PER_DAY = 86_400;
export const MILLIS_PER_MINUTE = SECONDS_PER_MINUTE * MILLIS_PER_SECOND;
const MILLIS_PER_HOUR = SECONDS_PER_HOUR * MILLIS_PER_SECOND;
export const MILLIS_PER_DAY = SECONDS_PER_DAY * MILLIS_PER_SECOND;
export const DAYS_PER_YEAR = 365;
const MONTHS_PER_YEAR = 12;
const MILLIS_PER_YEAR = DAYS_PER_YEAR * MILLIS_PER_DAY;
const MILLIS_PER_MONTH = MILLIS_PER_YEAR / MONTHS_PER_YEAR;

export type TimeUnit = "year" | "month" | "day" | "hour" | "minute" | "second";

export const UNIT_MILLIS: Record<TimeUnit, number> = {
  year: MILLIS_PER_YEAR,
  month: MILLIS_PER_MONTH,
  day: MILLIS_PER_DAY,
  hour: MILLIS_PER_HOUR,
  minute: MILLIS_PER_MINUTE,
  second: MILLIS_PER_SECOND,
};

export const TIME_SPANS = (Object.keys(UNIT_MILLIS) as TimeUnit[]).map((unit) => ({ unit, millis: UNIT_MILLIS[unit] }));

export const spanIn = (
  millis: number,
  units: readonly TimeUnit[],
  whole: (value: number) => number = Math.round,
): { amount: number; unit: TimeUnit } => {
  const spans = TIME_SPANS.filter((span) => units.includes(span.unit));
  const span = spans.find((candidate) => millis >= candidate.millis) ?? spans[spans.length - 1];
  return { amount: Math.max(1, whole(millis / span.millis)), unit: span.unit };
};

const UNTIL_UNITS: readonly TimeUnit[] = ["day", "hour", "minute", "second"];

const twoDigits = (value: number) => String(value).padStart(2, "0");

export const formatMediaTime = (seconds: number): string => {
  const whole = Math.round(seconds);
  const hours = Math.floor(whole / SECONDS_PER_HOUR);
  const minutes = Math.floor((whole % SECONDS_PER_HOUR) / SECONDS_PER_MINUTE);
  const rest = twoDigits(whole % SECONDS_PER_MINUTE);
  return hours ? `${hours}:${twoDigits(minutes)}:${rest}` : `${minutes}:${rest}`;
};

export const dayIndex = (millis: number): number =>
  Math.trunc((millis - new Date(millis).getTimezoneOffset() * MILLIS_PER_MINUTE) / MILLIS_PER_DAY);

const RECENT_DAYS = 1;
const WEEK_DAYS = 7;

export const capitalized = (text: string) => text.charAt(0).toLocaleUpperCase() + text.slice(1);

const relativeTime = () => localized("relative", (locale) => new Intl.RelativeTimeFormat(locale, { numeric: "auto" }));

export const formatNow = (): string => relativeTime().format(0, "second");

export const formatRecent = (millis: number): string => {
  const days = dayIndex(Date.now()) - dayIndex(millis);
  if (days < 0 || days > RECENT_DAYS) return formatDateShort(millis);
  const day = capitalized(relativeTime().format(-days, "day"));
  return days === 0 ? `${day} ${formatClock(millis)}` : day;
};

export const formatUntil = (millis: number, now: number): string => {
  const { amount, unit } = spanIn(Math.max(0, millis - now), UNTIL_UNITS);
  return relativeTime().format(amount, unit);
};

export const formatZoned = (millis: number): string =>
  dates("zoned", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "shortOffset",
  }).format(millis);

const zonePart = (style: "long" | "shortOffset", millis: number): string =>
  dates(`zone:${style}`, { timeZoneName: style })
    .formatToParts(millis)
    .find((part) => part.type === "timeZoneName")?.value ?? "";

export const zoneName = (millis: number): string => zonePart("long", millis);

export const zoneOffset = (millis: number): string => zonePart("shortOffset", millis);

export const formatDayTime = (millis: number): string =>
  dates("weekday", { weekday: "short", hour: "2-digit", minute: "2-digit" }).format(millis);

export const formatAhead = (millis: number): string => {
  const days = Math.max(0, dayIndex(millis) - dayIndex(Date.now()));
  if (days <= RECENT_DAYS) return `${capitalized(relativeTime().format(days, "day"))} ${formatClock(millis)}`;
  return days < WEEK_DAYS ? formatDayTime(millis) : formatDateTime(millis);
};

export const parseIsoMillis = (value: string): number | null => {
  const millis = Date.parse(value);
  return Number.isNaN(millis) ? null : millis;
};
