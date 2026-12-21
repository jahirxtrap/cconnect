import { authHeadersOf, backend, baseUrlOf, isConfigured, type Profile } from "./backend.svelte";

type Query = Record<string, string | number | boolean | undefined>;

interface Envelope<T> {
  success: boolean;
  status: number;
  message: string;
  data?: T;
}

export interface HttpResult<T> {
  ok: boolean;
  status: number;
  data: T | null;
}

export type Outcome<T, F> =
  | { ok: true; status: number; value: T; failure: null }
  | { ok: false; status: number; value: null; failure: F | null };

export const outcomeOf = <T, F, W = Record<string, unknown>>(
  result: HttpResult<W>,
  parse: (data: W) => T,
  failure: (raw: unknown) => F | null,
): Outcome<T, F> =>
  result.ok
    ? { ok: true, status: result.status, value: parse(result.data ?? ({} as W)), failure: null }
    : { ok: false, status: result.status, value: null, failure: failure(result.data) };

export interface HttpClient {
  call: <T>(method: string, path: string, query?: Query, body?: unknown, timeout?: number) => Promise<HttpResult<T>>;
  lines: <T>(path: string, body: unknown, onLine: (line: T) => void, signal: AbortSignal) => Promise<boolean>;
  get: <T>(path: string, query?: Query, timeout?: number) => Promise<T | null>;
  post: <T>(path: string, body?: unknown) => Promise<T | null>;
  put: <T>(path: string, body?: unknown) => Promise<T | null>;
  patch: <T>(path: string, body?: unknown) => Promise<T | null>;
  delete: <T>(path: string, query?: Query) => Promise<T | null>;
}

const withQuery = (base: string, path: string, query?: Query) => {
  const url = `${base}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) params.set(key, String(value));
  }
  const search = params.toString();
  return search ? `${url}?${search}` : url;
};

export const createHttp = (profile: () => Profile, extraHeaders?: () => Record<string, string>): HttpClient => {
  const send = (target: Profile, method: string, path: string, query?: Query, body?: unknown, signal?: AbortSignal) =>
    fetch(withQuery(baseUrlOf(target), path, query), {
      method,
      signal,
      headers: {
        ...authHeadersOf(target),
        ...(extraHeaders?.() ?? {}),
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body ?? {}),
    });

  const call = async <T>(
    method: string,
    path: string,
    query?: Query,
    body?: unknown,
    timeout?: number,
  ): Promise<HttpResult<T>> => {
    const target = profile();
    if (!isConfigured(target)) return { ok: false, status: 0, data: null };
    try {
      const response = await send(target, method, path, query, body, timeout ? AbortSignal.timeout(timeout) : undefined);
      const envelope = (await response.json()) as Envelope<T>;
      return { ok: envelope.success, status: envelope.status ?? response.status, data: envelope.data ?? null };
    } catch {
      return { ok: false, status: 0, data: null };
    }
  };

  const execute = async <T>(
    method: string,
    path: string,
    query?: Query,
    body?: unknown,
    timeout?: number,
  ): Promise<T | null> => {
    const result = await call<T>(method, path, query, body, timeout);
    return result.ok ? (result.data ?? ({} as T)) : null;
  };

  const lines = async <T>(path: string, body: unknown, onLine: (line: T) => void, signal: AbortSignal): Promise<boolean> => {
    const target = profile();
    if (!isConfigured(target)) return false;
    try {
      const response = await send(target, "POST", path, undefined, body, signal);
      if (!response.ok || !response.body) return false;
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let rest = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) return true;
        const parts = (rest + value).split("\n");
        rest = parts.pop() ?? "";
        for (const part of parts) if (part.trim()) onLine(JSON.parse(part) as T);
      }
    } catch {
      return false;
    }
  };

  return {
    call,
    lines,
    get: <T>(path: string, query?: Query, timeout?: number) => execute<T>("GET", path, query, undefined, timeout),
    post: <T>(path: string, body?: unknown) => execute<T>("POST", path, undefined, body ?? {}),
    put: <T>(path: string, body?: unknown) => execute<T>("PUT", path, undefined, body ?? {}),
    patch: <T>(path: string, body?: unknown) => execute<T>("PATCH", path, undefined, body ?? {}),
    delete: <T>(path: string, query?: Query) => execute<T>("DELETE", path, query),
  };
};

export const http = createHttp(() => backend.active);
