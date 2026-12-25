import { linkedFileName } from "$lib/data/format";
import { encodePath, fileNameOf, parentPath } from "$lib/data/paths";
import { backend, type Profile } from "./backend.svelte";
import { projectFileOf, projectFileUrl } from "./projectFilesApi";
import { remoteFileOf, remoteFileUrl } from "./remoteFileUrl";
import { sharedFolderUrl } from "./sharedApi";

const ABSOLUTE = /^([a-z][a-z\d+.-]*:|\/\/|#)/i;
const DISK_PATH = /^(?:[a-z]:)?[\\/]/i;
const DRIVE = /^[a-z]:/i;
const LINE_MARK = /(?::\d+(?:-\d+|:\d+)?|#L\d+(?:-L?\d+)?)$/i;
const BACKSLASHES = /\\/g;
const CLIMB = /(?:^|[\\/])\.\.?(?:[\\/]|$)/;
const ROOT = "file:///";

const decoded = (path: string): string | null => {
  try {
    return decodeURIComponent(path);
  } catch {
    return null;
  }
};

const resolved = (href: string, base: string): URL | null => (URL.canParse(href, base) ? new URL(href, base) : null);

const withoutClimbs = (path: string | null): string | null => (path !== null && !CLIMB.test(path) ? path : null);

/** The path a relative address stands for, read from a folder and never above its root. */
const pathFrom = (folder: string, href: string): string | null => {
  const target = resolved(href, `${ROOT}${folder ? `${encodePath(folder)}/` : ""}`);
  return target && withoutClimbs(decoded(target.pathname.slice(1)));
};

export const besideFile = (fileUrl: string, href: string): string | null => {
  if (!href || ABSOLUTE.test(href)) return null;
  const profile = backend.profileOf(fileUrl);
  const project = projectFileOf(fileUrl, profile);
  if (project) {
    const path = pathFrom(parentPath(project.path), href);
    return path === null ? null : projectFileUrl(project.project, path, profile);
  }
  const remote = remoteFileOf(fileUrl, profile);
  if (remote) {
    const path = pathFrom(parentPath(remote.path), href);
    return path === null ? null : remoteFileUrl(profile, remote.place, path);
  }
  const target = resolved(href.split("#")[0], sharedFolderUrl(fileUrl, profile) ?? "")?.href;
  return target && sharedFolderUrl(target, profile) ? target : null;
};

/** The project file a chat links to by its path, the whole one or the one from the chat's folder. */
export const projectLink = (project: string, folder: string, href: string, profile: Profile): string | null => {
  const path = decoded(href.replace(LINE_MARK, ""))?.replace(BACKSLASHES, "/");
  if (!path) return null;
  if (!DISK_PATH.test(path)) {
    const relative = ABSOLUTE.test(path) ? null : pathFrom("", encodePath(path));
    return relative ? projectFileUrl(project, relative, profile) : null;
  }
  const root = `${folder.replace(BACKSLASHES, "/").replace(/\/$/, "")}/`;
  const same = DRIVE.test(root) ? path.toLowerCase().startsWith(root.toLowerCase()) : path.startsWith(root);
  const inner = same ? withoutClimbs(path.slice(root.length)) : null;
  return inner === null ? null : projectFileUrl(project, inner, profile);
};

export const servedFileName = (url: string): string => {
  const profile = backend.profileOf(url);
  const project = projectFileOf(url, profile);
  return project ? fileNameOf(project.path) : linkedFileName(url);
};
