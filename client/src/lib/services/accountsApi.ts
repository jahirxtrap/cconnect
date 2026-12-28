import { authWire, emptyAuth, type AuthInput } from "$lib/data/auth";
import { serverDefaults } from "$lib/data/serverDefaults.svelte";
import { transfers } from "$lib/data/transfers.svelte";
import { authHeadersOf, backend, baseUrlOf, type Profile } from "./backend.svelte";
import { http, type HttpClient } from "./http";

export interface AccountProvider {
  baseUrl: string;
  model: string;
  contextScope: string;
}

export interface ProviderSettings extends AccountProvider {
  auth: AuthInput;
  compactWindow: number | null;
  apiFormat: string;
}

export interface Account {
  id: string;
  label: string;
  loggedIn: boolean;
  primary: boolean;
  provider: AccountProvider | null;
  delegate: boolean;
  purpose: string;
}

export interface ProviderProbe {
  baseUrl: string;
  apiFormat: string;
  models: string[];
  found: boolean;
  locked: boolean;
}

export interface ProviderPreset {
  id: string;
  label: string;
  baseUrl: string;
  defaultScope: string;
  pinsModel: boolean;
}

export interface AccountsSnapshot {
  accounts: Account[];
  default: string;
  providerUrl: string;
  presets: ProviderPreset[];
  scopes: string[];
  scopeDefault: string;
  compactWindows: number[];
  compactDefault: number | null;
}

type Wire = Record<string, any>;

const providerWire = ({ baseUrl, model, auth, contextScope, compactWindow, apiFormat }: ProviderSettings): Wire => ({
  base_url: baseUrl,
  model,
  auth: authWire(auth),
  context_scope: contextScope,
  compact_window: compactWindow,
  api_format: apiFormat,
});

const parse = (data: Wire): Account => ({
  id: data.id ?? "",
  label: data.label ?? "",
  loggedIn: data.logged_in === true,
  primary: data.primary === true,
  provider: data.provider
    ? {
        baseUrl: data.provider.base_url ?? "",
        model: data.provider.model ?? "",
        contextScope: data.provider.context_scope ?? "",
      }
    : null,
  delegate: data.delegate === true,
  purpose: data.purpose ?? "",
});

export const exportUrl = (id: string, profile: Profile = backend.active) =>
  `${baseUrlOf(profile)}/accounts/${encodeURIComponent(id)}/export`;

export const importUrl = (label: string, profile: Profile = backend.active) =>
  `${baseUrlOf(profile)}/accounts/import?label=${encodeURIComponent(label)}`;

export const createAccountsApi = (client: HttpClient) => ({
  async list(): Promise<AccountsSnapshot | null> {
    const data = await client.get<Wire>("/accounts");
    if (!data) return null;
    return {
      accounts: (data.accounts ?? []).map(parse),
      default: data.default ?? "",
      providerUrl: data.provider_url ?? "",
      presets: (data.provider_presets ?? []).map((preset: Wire) => ({
        id: preset.id ?? "",
        label: preset.label ?? "",
        baseUrl: preset.base_url ?? "",
        defaultScope: preset.default_scope ?? "",
        pinsModel: preset.pin_model !== false,
      })),
      scopes: data.provider_scopes ?? [],
      scopeDefault: data.provider_scope_default ?? "",
      compactWindows: data.provider_compact_windows ?? [],
      compactDefault: data.provider_compact_default ?? null,
    };
  },

  async create(label: string): Promise<Account | null> {
    const data = await client.post<Wire>("/accounts", { label });
    if (data) serverDefaults.bump();
    return data && parse(data);
  },

  async detectProvider(baseUrl = "", auth = emptyAuth(), apiFormat = ""): Promise<ProviderProbe | null> {
    const data = await client.post<Wire>("/accounts/provider/probe", {
      base_url: baseUrl,
      auth: authWire(auth),
      api_format: apiFormat,
    });
    if (!data) return null;
    return {
      baseUrl: data.base_url ?? "",
      apiFormat: data.api_format ?? "",
      models: data.models ?? [],
      found: data.found === true,
      locked: data.locked === true,
    };
  },

  async provider(id: string): Promise<ProviderSettings | null> {
    const data = await client.get<Wire>(`/accounts/${id}/provider`);
    if (!data) return null;
    const auth = data.auth ?? {};
    return {
      baseUrl: data.base_url ?? "",
      model: data.model ?? "",
      contextScope: data.context_scope ?? "",
      compactWindow: data.compact_window ?? null,
      apiFormat: data.api_format ?? "",
      auth: {
        kind: auth.kind ?? "none",
        token: auth.token ?? "",
        user: auth.user ?? "",
        password: auth.password ?? "",
        headerName: auth.header_name ?? "",
        headerValue: auth.header_value ?? "",
      },
    };
  },

  async updateProvider(id: string, provider: ProviderSettings): Promise<boolean> {
    const done = (await client.put(`/accounts/${id}/provider`, providerWire(provider))) !== null;
    if (done) serverDefaults.bump();
    return done;
  },

  async createProvider(label: string, provider: ProviderSettings): Promise<Account | null> {
    const data = await client.post<Wire>("/accounts/provider", { label, ...providerWire(provider) });
    if (data) serverDefaults.bump();
    return data && parse(data);
  },

  async rename(id: string, label: string): Promise<boolean> {
    const done = (await client.put(`/accounts/${id}`, { label })) !== null;
    if (done) serverDefaults.bump();
    return done;
  },

  async setDelegation(id: string, delegate: boolean, purpose: string): Promise<boolean> {
    return (await client.put(`/accounts/${id}/delegation`, { delegate, purpose })) !== null;
  },

  async remove(id: string): Promise<boolean> {
    const done = (await client.delete(`/accounts/${id}`)) !== null;
    if (done) serverDefaults.bump();
    return done;
  },

  async loginExpiry(id: string): Promise<string | null> {
    const data = await client.get<{ expires_at: string | null }>(`/accounts/${id}/login`);
    return data?.expires_at ?? null;
  },

  async startLogin(id: string): Promise<string | null> {
    const data = await client.post<Wire>(`/accounts/${id}/login`);
    return data?.url ?? null;
  },

  async submitCode(id: string, code: string): Promise<boolean> {
    const done = (await client.post(`/accounts/${id}/login/code`, { code })) !== null;
    if (done) serverDefaults.bump();
    return done;
  },

  async cancelLogin(id: string): Promise<void> {
    await client.delete(`/accounts/${id}/login`);
  },

  exportUrl,

  async importBundle(file: File, label: string): Promise<boolean> {
    return transfers.task("upload", file.name, async (_onProgress, signal) => {
      try {
        const response = await fetch(importUrl(label), {
          method: "POST",
          headers: authHeadersOf(backend.active),
          body: file,
          signal,
        });
        if (response.ok) serverDefaults.bump();
        return response.ok;
      } catch {
        return false;
      }
    });
  },
});

export type AccountsApi = ReturnType<typeof createAccountsApi>;

export const accountsApi = createAccountsApi(http);
