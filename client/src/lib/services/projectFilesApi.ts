import { toFileKind, type FileKind } from "$lib/data/previewKind";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { authHeadersOf, backend, baseUrlOf, servedBy, type Profile } from "./backend.svelte";
import { createHttp } from "./http";
import { archiveKey, LEFT_LOCKED, onArchive, opensArchive } from "./lockedArchives";
import { isRemoteUrl } from "./remoteFileUrl";

export interface ProjectEntry {
  name: string;
  path: string;
  isDir: boolean;
  size: number;
  modified: number;
  items: number;
  status: string;
  ignored: boolean;
  repo: boolean;
  repoRoot: string;
  repoPath: string;
  locked: boolean;
  kind: FileKind | null;
}

export interface ProjectDiff {
  added: number[];
  removed: Record<number, string[]>;
}

export interface ProjectListing {
  path: string;
  entries: ProjectEntry[];
  tracked: boolean;
  unlocked: boolean;
}

type Wire = Record<string, any>;

const parseEntry = (raw: Wire): ProjectEntry => ({
  name: raw.name ?? "",
  path: raw.path ?? "",
  isDir: raw.is_dir === true,
  size: raw.size ?? 0,
  modified: raw.modified ?? 0,
  items: raw.items ?? 0,
  status: raw.status ?? "",
  ignored: raw.ignored === true,
  repo: raw.repo === true,
  repoRoot: raw.repo_root ?? "",
  repoPath: raw.repo_path ?? "",
  locked: raw.locked === true,
  kind: toFileKind(raw.kind),
});

const PROJECTS = "/projects";
const FILE_ROUTE = "file";
const ARCHIVE_FILE_ROUTE = "archive-file";
const UNLOCK_ROUTE = "archive-unlock";
const KEYED_ROUTES = [FILE_ROUTE, ARCHIVE_FILE_ROUTE];
const PATH_PARAM = "path";

const projectBase = (projectKey: string) => `${PROJECTS}/${encodeURIComponent(projectKey)}`;

export const projectFileUrl = (
  projectKey: string,
  path: string,
  profile: Profile = backend.active,
) => `${baseUrlOf(profile)}${projectBase(projectKey)}/${FILE_ROUTE}?${PATH_PARAM}=${encodeURIComponent(path)}`;

export const projectArchiveFileUrl = (
  projectKey: string,
  path: string,
  inner: string,
  profile: Profile = backend.active,
) => {
  const root = projectBase(projectKey);
  const query = new URLSearchParams({ [PATH_PARAM]: path, inner, key: archiveKey({ profile, root, path }) });
  return `${baseUrlOf(profile)}${root}/${ARCHIVE_FILE_ROUTE}?${query}`;
};

const projectRouteOf = (url: string, profile: Profile): string | null => {
  const route = url.split("?")[0];
  return route.startsWith(`${baseUrlOf(profile)}${PROJECTS}/`) ? route.slice(route.lastIndexOf("/") + 1) : null;
};

const keyedFile = (url: string, profile: Profile) =>
  KEYED_ROUTES.includes(projectRouteOf(url, profile) ?? "") || isRemoteUrl(url, profile);

export const fileHeaders = (url: string, profile: Profile): Record<string, string> =>
  servedBy(url, profile)
    ? { ...authHeadersOf(profile), ...(keyedFile(url, profile) ? securityKeys.headersFor(profile) : {}) }
    : {};

export const projectFileOf = (
  url: string,
  profile: Profile = backend.active,
): { project: string; path: string } | null => {
  if (projectRouteOf(url, profile) !== FILE_ROUTE) return null;
  const [route, query] = url.split("?");
  const key = route.slice(`${baseUrlOf(profile)}${PROJECTS}/`.length, route.lastIndexOf("/"));
  return { project: decodeURIComponent(key), path: new URLSearchParams(query).get(PATH_PARAM) ?? "" };
};

export const projectFolderUrl = (url: string, profile: Profile = backend.active): string | null => {
  if (projectRouteOf(url, profile) !== FILE_ROUTE) return null;
  const [route, query] = url.split("?");
  const path = new URLSearchParams(query).get(PATH_PARAM) ?? "";
  return `${route}?${PATH_PARAM}=${encodeURIComponent(path.slice(0, path.lastIndexOf("/") + 1))}`;
};

export const createProjectFilesApi = (profile: () => Profile) => {
  const keyed = (key: string) => createHttp(profile, () => securityKeys.headers(key));
  const client = createHttp(profile, () => securityKeys.headersFor(profile()));

  return {
    async tree(projectKey: string, path = "", key = securityKeys.keyFor(profile())): Promise<ProjectListing | null> {
      const target = profile();
      const data = await keyed(key).get<Wire>(`${projectBase(projectKey)}/tree`, { path });
      if (!data) return null;
      const listing = {
        path: data.path ?? "",
        entries: Array.isArray(data.entries) ? data.entries.map(parseEntry) : [],
        tracked: data.tracked === true,
        unlocked: data.unlocked === true,
      };
      securityKeys.judge(target, key, listing.unlocked);
      return listing;
    },

    async archive(projectKey: string, path: string, inner = ""): Promise<ProjectEntry[] | null | typeof LEFT_LOCKED> {
      const root = projectBase(projectKey);
      const data = await onArchive({ profile: profile(), root, path }, client, `${root}/${UNLOCK_ROUTE}`, (key) =>
        client.call<Wire[]>("GET", `${root}/archive`, { path, inner, key }),
      );
      return Array.isArray(data) ? data.map(parseEntry) : data === LEFT_LOCKED ? data : null;
    },

    opensArchive(projectKey: string, path: string): Promise<boolean> {
      const root = projectBase(projectKey);
      return opensArchive({ profile: profile(), root, path }, client, `${root}/${UNLOCK_ROUTE}`);
    },

    async search(projectKey: string, query: string): Promise<ProjectEntry[] | null> {
      const data = await client.get<Wire[]>(`${projectBase(projectKey)}/search`, { q: query });
      return Array.isArray(data) ? data.map(parseEntry) : null;
    },

    async changes(projectKey: string): Promise<ProjectEntry[] | null> {
      const data = await client.get<Wire[]>(`${projectBase(projectKey)}/changes`);
      return Array.isArray(data) ? data.map(parseEntry) : null;
    },

    async info(projectKey: string, path: string): Promise<Wire | null> {
      return await client.get<Wire>(`${projectBase(projectKey)}/info`, { path });
    },

    async diff(projectKey: string, path: string): Promise<ProjectDiff | null> {
      const data = await client.get<Wire>(`${projectBase(projectKey)}/diff`, { path });
      if (!data) return null;
      return {
        added: Array.isArray(data.added) ? data.added : [],
        removed: (data.removed ?? {}) as Record<number, string[]>,
      };
    },
  };
};

export const projectFilesApi = createProjectFilesApi(() => backend.active);
