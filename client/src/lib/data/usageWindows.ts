import { t } from "$lib/i18n/index.svelte";
import { formatSeconds } from "./format";
import { formatClock, formatDayTime, MILLIS_PER_DAY, MILLIS_PER_SECOND } from "./time";
import { list as listOf, number as numberOf, record as recordOf, text as textOf, type Wire } from "./wire";

export const ALERT_PERCENT = 90;

const WINDOW_LABELS: Record<string, string> = {
  session: "USAGE_SESSION",
  week: "USAGE_WEEK",
  spend: "USAGE_SPEND",
};

export const resetsText = (millis: number | null, now = Date.now()): string | null => {
  const remaining = millis === null ? 0 : millis - now;
  if (millis === null || remaining <= 0) return null;
  if (remaining < MILLIS_PER_DAY) return t("RESETS_IN", formatSeconds(remaining / MILLIS_PER_SECOND));
  return t("RESETS_ON", formatDayTime(millis));
};

export const usageWindowLabel = (id: string): string => (id in WINDOW_LABELS ? t(WINDOW_LABELS[id]) : id);

export interface LimitWindow {
  id: string;
  percent: number;
  resetsAt: number | null;
  severity: string | null;
}

export type LimitTone = "accent" | "orange" | "red";

const SEVERITY_TONES: Record<string, LimitTone> = {
  warning: "orange",
  critical: "red",
};

export const severityTone = (severity: string | null): LimitTone =>
  (severity && SEVERITY_TONES[severity]) || "accent";

export const limitTone = (window: LimitWindow): LimitTone => severityTone(window.severity);

export interface UsageShare {
  key: string;
  label: string;
  percent: number;
}

export interface UsageWindow {
  id: string;
  percent: number;
  resetsAt: string | null;
  unused: boolean;
  detail: string | null;
  severity: string | null;
  model: string | null;
  share: number | null;
  breakdown: UsageShare[];
}

export const usageTitle = (window: UsageWindow): string =>
  window.model ? t("USAGE_WEEK_MODEL", window.model) : usageWindowLabel(window.id);

export interface Usage {
  plan: string | null;
  windows: UsageWindow[];
  error: string | null;
  reason: string | null;
  retryAt: number | null;
}

const RATE_LIMITED = "rate_limited";

const USAGE_REASONS: Record<string, string> = {
  provider: "USAGE_PROVIDER",
  signed_out: "ACCOUNT_PENDING",
  unauthorized: "USAGE_SIGN_IN_AGAIN",
  unavailable: "USAGE_FAILED",
  [RATE_LIMITED]: "USAGE_FAILED",
};

export const usageErrorText = (usage: Usage | null): string | null => {
  if (!usage?.error) return null;
  if (usage.reason === RATE_LIMITED && usage.retryAt !== null) {
    return t("USAGE_RATE_LIMITED", formatClock(usage.retryAt * MILLIS_PER_SECOND));
  }
  const key = usage.reason ? USAGE_REASONS[usage.reason] : undefined;
  return key ? t(key) : usage.error;
};

export const USAGE_SPANS = ["day", "week"] as const;

export const USAGE_KINDS = ["models", "mcp_servers", "plugins", "skills", "agents"] as const;

export type UsageSources = Record<(typeof USAGE_SPANS)[number], Record<(typeof USAGE_KINDS)[number], UsageShare[]>>;

const sharesOf = (raw: Wire, key: string): UsageShare[] =>
  listOf(raw, key).map((row) => ({
    key: textOf(row, "key") ?? "",
    label: textOf(row, "label") ?? "",
    percent: numberOf(row, "percent") ?? 0,
  }));

const kindsOf = (raw: Wire): UsageSources["day"] => ({
  models: sharesOf(raw, "models"),
  mcp_servers: sharesOf(raw, "mcp_servers"),
  plugins: sharesOf(raw, "plugins"),
  skills: sharesOf(raw, "skills"),
  agents: sharesOf(raw, "agents"),
});

export const usageSourcesOf = (data: Wire): UsageSources => ({
  day: kindsOf(recordOf(data, "day")),
  week: kindsOf(recordOf(data, "week")),
});

export const usageOf = (data: Wire): Usage => ({
  plan: textOf(data, "plan"),
  windows: listOf(data, "windows").map((window) => ({
    id: textOf(window, "id") ?? "",
    percent: numberOf(window, "percent") ?? 0,
    resetsAt: textOf(window, "resets_at"),
    unused: window.unused === true,
    detail: textOf(window, "detail"),
    severity: textOf(window, "severity"),
    model: textOf(window, "model"),
    share: numberOf(window, "share"),
    breakdown: sharesOf(window, "breakdown"),
  })),
  error: textOf(data, "error"),
  reason: textOf(data, "reason"),
  retryAt: numberOf(data, "retry_at"),
});
