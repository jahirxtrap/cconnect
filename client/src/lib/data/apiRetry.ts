export interface ApiRetry {
  attempt: number;
  maxRetries: number;
  delayMs: number;
  until: number;
  error: string | null;
  noResponse: boolean;
  resetsAt: number | null;
}

const REASONS: Record<string, string> = {
  overloaded: "STATUS_RETRY_OVERLOADED",
  rate_limit: "STATUS_RETRY_RATE_LIMIT",
  server_error: "STATUS_RETRY_SERVER_ERROR",
};

export const retryReason = (retry: ApiRetry): string | null => {
  if (retry.noResponse) return "STATUS_RETRY_NO_RESPONSE";
  if (retry.resetsAt !== null) return REASONS.rate_limit;
  return (retry.error && REASONS[retry.error]) ?? null;
};
