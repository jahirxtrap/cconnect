import { pathName } from "./paths";
import { flag, number, text, type Wire } from "./wire";
import { MILLIS_PER_SECOND } from "./time";

export interface ProjectInfo {
  projectKey: string;
  path: string | null;
  name: string | null;
  customName: boolean;
  sessionCount: number;
  lastActive: number | null;
}

export interface ChatCategory {
  id: string;
  name: string;
  position: number;
  color: string | null;
  projectKey: string | null;
}

export interface ChatPlacement {
  sessionId: string;
  categoryId: string | null;
  position: number;
  agent: string | null;
}

export interface SessionInfo {
  sessionId: string;
  projectKey: string | null;
  path: string | null;
  lastActive: number | null;
  size: number;
  preview: string | null;
  title: string | null;
  color: string | null;
  activity: string | null;
  activitySince: number | null;
  awaiting: string | null;
  resident: boolean;
  kept: boolean;
  terminal: boolean;
  rewind: string | null;
}

export const sessionInfo = (
  known: Pick<SessionInfo, "sessionId" | "projectKey" | "path"> & Partial<SessionInfo>,
): SessionInfo => ({
  lastActive: null,
  size: 0,
  preview: null,
  title: null,
  color: null,
  activity: null,
  activitySince: null,
  awaiting: null,
  resident: false,
  kept: false,
  terminal: false,
  rewind: null,
  ...known,
});

export const parseProject = (raw: Wire): ProjectInfo => ({
  projectKey: text(raw, "project_key") ?? "",
  path: text(raw, "path"),
  name: text(raw, "name"),
  customName: flag(raw, "custom_name"),
  sessionCount: number(raw, "session_count") ?? 0,
  lastActive: number(raw, "last_active"),
});

const secondsToMillis = (seconds: number | null): number | null => (seconds === null ? null : seconds * MILLIS_PER_SECOND);

export const parseSession = (raw: Wire): SessionInfo => ({
  sessionId: text(raw, "session_id") ?? "",
  projectKey: text(raw, "project_key"),
  path: text(raw, "path"),
  lastActive: number(raw, "last_active"),
  size: number(raw, "size") ?? 0,
  preview: text(raw, "preview"),
  title: text(raw, "title"),
  color: text(raw, "color"),
  activity: text(raw, "activity"),
  activitySince: secondsToMillis(number(raw, "activity_since")),
  awaiting: text(raw, "awaiting"),
  resident: flag(raw, "resident"),
  kept: flag(raw, "kept"),
  terminal: flag(raw, "terminal"),
  rewind: text(raw, "rewind"),
});

export const parseCategory = (raw: Wire): ChatCategory => ({
  id: text(raw, "id") ?? "",
  name: text(raw, "name") ?? "",
  position: number(raw, "position") ?? 0,
  color: text(raw, "color"),
  projectKey: text(raw, "project_key"),
});

const PROJECT_KEY_SEPARATOR = /[^A-Za-z0-9]/g;

export const projectKeyOf = (path: string): string => path.replace(PROJECT_KEY_SEPARATOR, "-");

export const projectLabel = (project: ProjectInfo): string =>
  project.name ?? pathName(project.path) ?? project.projectKey;

const SESSION_ID_PREVIEW = 8;

export const sessionIdPreview = (sessionId: string): string => sessionId.slice(0, SESSION_ID_PREVIEW);

export const sessionLabel = (session: Pick<SessionInfo, "sessionId" | "title" | "preview">): string =>
  session.title ?? session.preview ?? sessionIdPreview(session.sessionId);

export const sessionLabelOf = (sessions: readonly SessionInfo[] | undefined, sessionId: string): string => {
  const session = sessions?.find((item) => item.sessionId === sessionId);
  return session ? sessionLabel(session) : sessionIdPreview(sessionId);
};

export const COMPACTING_ACTIVITY = "compacting";

const BUSY_ACTIVITIES = ["waiting", "working", "retrying", COMPACTING_ACTIVITY];

export const isBusyActivity = (activity: string | null): boolean => BUSY_ACTIVITIES.includes(activity ?? "");

export const PERSISTENT_ACTIVITY = "persistent";

export const BACKGROUND_ACTIVITY = "background";

export const FORKING_ACTIVITY = "forking";

export const RENAMING_ACTIVITY = "renaming";

export const canFork = (activity: string | null): boolean =>
  !isBusyActivity(activity) && activity !== BACKGROUND_ACTIVITY && activity !== FORKING_ACTIVITY;

export const isIdleResident = (activity: string | null): boolean =>
  activity === PERSISTENT_ACTIVITY || activity === BACKGROUND_ACTIVITY;

export const closingLosesWork = (activity: string | null, kept: boolean): boolean =>
  kept || isBusyActivity(activity) || activity === BACKGROUND_ACTIVITY;

export const isPersistentSession = (activity: string | null, resident: boolean): boolean =>
  resident || activity === PERSISTENT_ACTIVITY;

export const projectFilePath = (base: string | null, relative: string): string => {
  if (!base) return relative;
  const separator = base.includes("\\") ? "\\" : "/";
  const root = base.replace(/[\\/]+$/, "");
  return [root, ...relative.split("/")].join(separator);
};

export const projectNameOf = (projects: ProjectInfo[], key: string, fallbackPath?: string | null): string => {
  const found = projects.find((item) => item.projectKey === key);
  if (found) return projectLabel(found);
  return pathName(fallbackPath?.trim()) ?? key;
};

export const parsePlacement = (raw: Wire): ChatPlacement => ({
  sessionId: text(raw, "session_id") ?? "",
  categoryId: text(raw, "category_id"),
  position: number(raw, "position") ?? 0,
  agent: text(raw, "agent"),
});

export const placementKey = (agent: string | null, sessionId: string) => (agent ? `${agent}\n${sessionId}` : sessionId);
