import { untrack } from "svelte";
import type { AuthInput, AuthKind } from "$lib/data/auth";
import { projectKeyOf } from "$lib/data/models";
import { withQuery } from "$lib/data/url";
import { isTauri } from "$lib/platform";
import { secureStore } from "$lib/platform/secureStorage";
import { store, windowStore } from "$lib/platform/storage";

export interface EnvironmentProfile {
  id: string;
  name: string;
  kind: "http" | "https";
  host: string;
  port: number | null;
  authKind: AuthKind;
  authToken: string;
  authUser: string;
  authPassword: string;
  authHeaderName: string;
  authHeaderValue: string;
  directory: string;
  projectLocked: boolean;
  account: string;
  model: string;
  effort: string;
  ultracode: boolean | null;
  permissionMode: string;
  streaming: boolean | null;
  accent: string | null;
}

const LEGACY_LOCK = "locked_project";

const ENVIRONMENTS_KEY = "environments";

const ACTIVE_KEY = "environments.active";

const REFERENCE_MARK = /^([^\s"'<>]+?|[^"\n]+?(?=\.ccref"))\.ccref(?![\w%-]|\.\w)/i;

export const legacyLocked = (directory: string, lockedKey: string): boolean =>
  !!lockedKey && !!directory.trim() && projectKeyOf(directory.trim()) === lockedKey;

const adopted = (profile: EnvironmentProfile, lockedKey: string): EnvironmentProfile => ({
  ...profile,
  projectLocked: profile.projectLocked ?? legacyLocked(profile.directory, lockedKey),
  accent: profile.accent ?? null,
});

export const DEFAULT_PORT = 8723;
export const HTTPS_PORT = 443;
const PLAIN_PORT = 80;
const RADIX = 10;

export const blankEnvironment = (): EnvironmentProfile => ({
  id: crypto.randomUUID(),
  name: "",
  kind: isTauri ? "http" : "https",
  host: "",
  port: isTauri ? DEFAULT_PORT : null,
  authKind: "none",
  authToken: "",
  authUser: "",
  authPassword: "",
  authHeaderName: "",
  authHeaderValue: "",
  directory: "",
  projectLocked: false,
  account: "",
  model: "",
  effort: "",
  ultracode: null,
  permissionMode: "",
  streaming: null,
  accent: null,
});

export type Profile = EnvironmentProfile | null;

export const lockedProjectOf = (profile: Profile): string =>
  profile?.projectLocked && profile.directory.trim() ? projectKeyOf(profile.directory.trim()) : "";

export const openableIn = (profile: Profile, projectKey: string | null | undefined): boolean => {
  const locked = lockedProjectOf(profile);
  return !locked || projectKey === locked;
};

export const address = (profile: EnvironmentProfile) =>
  profile.port !== null ? `${profile.host}:${profile.port}` : profile.host;

const secure = (profile: EnvironmentProfile) => profile.kind === "https";

const portSuffix = (profile: EnvironmentProfile) => {
  if (profile.port === null) return "";
  return profile.port === (secure(profile) ? HTTPS_PORT : PLAIN_PORT) ? "" : `:${profile.port}`;
};

const origin = (profile: EnvironmentProfile, socket: boolean) => {
  const scheme = socket ? (secure(profile) ? "wss" : "ws") : secure(profile) ? "https" : "http";
  return `${scheme}://${profile.host}${portSuffix(profile)}`;
};

export const originOf = (profile: EnvironmentProfile) => origin(profile, false);

export interface HostAddress {
  kind: EnvironmentProfile["kind"];
  host: string;
  port: string;
}

export const parseHostInput = (input: string): HostAddress | null => {
  const raw = input.trim();
  const separator = raw.indexOf("://");
  if (separator <= 0) return null;
  const scheme = raw.slice(0, separator).toLowerCase();
  const kind = scheme === "https" || scheme === "wss" ? "https" : scheme === "http" || scheme === "ws" ? "http" : null;
  if (kind === null) return null;
  const fallback = String(kind === "https" ? HTTPS_PORT : PLAIN_PORT);
  const rest = raw.slice(separator + 3).split("/")[0].split("?")[0];
  const colon = rest.indexOf(":");
  if (colon < 0) return { host: rest, port: fallback, kind };
  const digits = rest.slice(colon + 1).replace(/\D/g, "");
  return { host: rest.slice(0, colon), port: digits || fallback, kind };
};

export const addressFields = ({ kind, host, port }: HostAddress): Pick<EnvironmentProfile, "kind" | "host" | "port"> => ({
  kind,
  host,
  port: kind === "https" ? null : Number.parseInt(port, RADIX) || DEFAULT_PORT,
});

export const authOf = (profile: EnvironmentProfile): AuthInput => ({
  kind: profile.authKind,
  token: profile.authToken,
  user: profile.authUser,
  password: profile.authPassword,
  headerName: profile.authHeaderName,
  headerValue: profile.authHeaderValue,
});

export const authFields = (auth: AuthInput) => ({
  authKind: auth.kind,
  authToken: auth.token.trim(),
  authUser: auth.user.trim(),
  authPassword: auth.password,
  authHeaderName: auth.headerName.trim(),
  authHeaderValue: auth.headerValue.trim(),
});

export const isConfigured = (profile: Profile): profile is EnvironmentProfile => !!profile?.host;

export const baseUrlOf = (profile: Profile) => (isConfigured(profile) ? `${origin(profile, false)}/api` : "");

export const servedBy = (url: string, profile: Profile) => url.startsWith(`${baseUrlOf(profile)}/`);

export const sharedRootOf = (profile: Profile) => `${baseUrlOf(profile) || "/api"}/shared`;

export const tokenOf = (profile: Profile) => (profile?.authKind === "bearer" ? profile.authToken : "");

export const withToken = (url: string, profile: Profile) => {
  const token = tokenOf(profile);
  return token ? withQuery(url, "token", token) : url;
};

export const socketUrlOf = (profile: Profile, path: string) =>
  isConfigured(profile) ? withToken(`${origin(profile, true)}/api${path}`, profile) : "";

export const authHeadersOf = (profile: Profile): Record<string, string> => {
  if (!profile) return {};
  const token = tokenOf(profile);
  if (token) return { Authorization: `Bearer ${token}` };
  if (profile.authKind === "basic" && (profile.authUser || profile.authPassword)) {
    return { Authorization: `Basic ${btoa(`${profile.authUser}:${profile.authPassword}`)}` };
  }
  if (profile.authKind === "header" && profile.authHeaderName && profile.authHeaderValue) {
    return { [profile.authHeaderName]: profile.authHeaderValue };
  }
  return {};
};

export const profileKey = (profile: Profile) =>
  isConfigured(profile)
    ? `${baseUrlOf(profile)}|${Object.entries(authHeadersOf(profile))
        .map(([header, value]) => `${header}=${value}`)
        .join(",")}`
    : "";

class Backend {
  readonly environments = $derived(
    secureStore
      .get<EnvironmentProfile[]>(ENVIRONMENTS_KEY, [])
      .map((profile) => adopted(profile, store.get(LEGACY_LOCK, ""))),
  );
  readonly activeId = $derived(windowStore.get<string | null>(ACTIVE_KEY, null));
  schemes = $state<Record<string, string>>({});
  #directoryRevisions = $state<Record<string, number>>({});
  #directories = new Map<string, string>();

  constructor() {
    $effect.root(() => {
      $effect(() => {
        for (const profile of this.environments) {
          const mark = `${profile.directory}\n${profile.projectLocked}`;
          const before = this.#directories.get(profile.id);
          this.#directories.set(profile.id, mark);
          if (before !== undefined && before !== mark) {
            untrack(() => (this.#directoryRevisions[profile.id] = this.directoryRevisionOf(profile) + 1));
          }
        }
      });
    });
    if (!store.get(LEGACY_LOCK, "")) return;
    this.save(this.environments);
    store.remove(LEGACY_LOCK);
  }

  directoryRevisionOf(profile: Profile): number {
    return profile ? (this.#directoryRevisions[profile.id] ?? 0) : 0;
  }

  rememberScheme(profile: Profile, scheme: string) {
    if (profile && scheme) this.schemes[profile.id] = scheme;
  }

  schemeOf(profile: Profile): string {
    return (profile && this.schemes[profile.id]) || "";
  }

  resolveShared(text: string, profile: Profile = this.active): string {
    const scheme = this.schemeOf(profile);
    if (!scheme) return text;
    const [before, ...addresses] = text.split(scheme);
    return [before, ...addresses.map((address) => address.replace(REFERENCE_MARK, "$1"))].join(sharedRootOf(profile));
  }

  /** The environment that serves a URL, the active one when several do or none does. */
  profileOf(url: string): Profile {
    if (servedBy(url, this.active)) return this.active;
    return this.environments.find((profile) => servedBy(url, profile)) ?? this.active;
  }

  readonly active = $derived(
    this.environments.find((profile) => profile.id === this.activeId) ?? this.environments[0] ?? null,
  );

  readonly configured = $derived(isConfigured(this.active));

  readonly baseUrl = $derived(baseUrlOf(this.active));

  readonly authHeaders = $derived(authHeadersOf(this.active));

  find(id: string | null): Profile {
    return this.environments.find((profile) => profile.id === id) ?? this.active;
  }

  socketUrl(path: string): string {
    return socketUrlOf(this.active, path);
  }

  select(id: string) {
    windowStore.set(ACTIVE_KEY, id);
  }

  save(environments: EnvironmentProfile[]) {
    secureStore.set(ENVIRONMENTS_KEY, environments);
  }

  keep(profile: EnvironmentProfile) {
    const known = this.environments.some((item) => item.id === profile.id);
    this.save(known ? this.environments.map((item) => (item.id === profile.id ? profile : item)) : [...this.environments, profile]);
    if (!this.activeId) this.select(profile.id);
  }

  update(id: string | null, patch: Partial<EnvironmentProfile>) {
    this.save(
      this.environments.map((profile) => (profile.id === id ? { ...profile, ...patch } : profile)),
    );
  }
}

export const backend = new Backend();

/** The environment active when called, with its later edits, whichever is active afterwards. */
export const pinnedProfile = (): (() => Profile) => {
  const id = untrack(() => backend.active?.id);
  return () => backend.environments.find((profile) => profile.id === id) ?? null;
};

export const environmentOptions = () =>
  backend.environments.map((profile) => ({ value: profile.id, label: profile.name, subtitle: address(profile) }));
