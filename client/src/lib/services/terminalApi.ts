import { judgeKey } from "$lib/data/keyGate.svelte";
import type { ChatTerminalScreen } from "$lib/data/settings.svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { authHeadersOf, backend, baseUrlOf, type Profile } from "./backend.svelte";
import { createHttp } from "./http";

export interface PtyInfo {
  backend: "pty" | "conpty" | "winpty";
  build: number | null;
}

export interface TerminalInfo {
  id: string;
  title: string;
  cwd: string;
  shell: string;
  pty: PtyInfo | null;
  cols: number;
  rows: number;
  alive: boolean;
  busy: boolean;
  exit_status: number | null;
  created_at: number;
}

export interface TerminalRequest {
  cwd?: string[];
  title?: string;
  cols: number;
  rows: number;
}

export const listTerminals = async (
  key = securityKeys.current,
  profile: Profile = backend.active,
): Promise<TerminalInfo[] | null> => {
  const result = await createHttp(() => profile, () => securityKeys.headers(key)).call<TerminalInfo[]>("GET", "/terminal/sessions");
  judgeKey(profile, key, result);
  return result.ok ? (result.data ?? []) : null;
};

export const openTerminal = (profile: Profile, key: string, request: TerminalRequest) =>
  createHttp(() => profile, () => securityKeys.headers(key)).call<TerminalInfo>("POST", "/terminal/sessions", undefined, request);

export interface ChatTerminalRequest {
  session: string | null;
  agent: string | null;
  cwd: string;
  account: string;
  model: string;
  effort: string;
  ultracode: boolean;
  permission_mode: string;
  capabilities: readonly string[];
  title: string | null;
  cols: number;
  rows: number;
  screen: ChatTerminalScreen;
  take: boolean;
}

export interface ChatTerminalInfo extends TerminalInfo {
  session: string | null;
}

export const openChatTerminal = (profile: Profile, key: string, request: ChatTerminalRequest) =>
  createHttp(() => profile, () => securityKeys.headers(key)).call<ChatTerminalInfo>("POST", "/terminal/chat", undefined, request);

export const chatTerminalImage = async (profile: Profile, uri: string): Promise<Blob | null> => {
  try {
    const response = await fetch(`${baseUrlOf(profile)}/terminal/chat/image?uri=${encodeURIComponent(uri)}`, {
      headers: { ...authHeadersOf(profile), ...securityKeys.headersFor(profile) },
    });
    return response.ok ? await response.blob() : null;
  } catch {
    return null;
  }
};

export const closeTerminal = (id: string, profile: Profile = backend.active) =>
  createHttp(() => profile, () => securityKeys.headersFor(profile)).delete(`/terminal/sessions/${id}`);