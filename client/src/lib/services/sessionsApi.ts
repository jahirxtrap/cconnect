import { parseCategory, type ChatCategory } from "$lib/data/models";
import { promptCacheOf, type PromptCache } from "$lib/data/promptCache";
import { parseSessionMessage, type SessionMessage } from "$lib/data/sessionMessages";
import { http, type HttpClient, type HttpResult } from "./http";
import type { ProjectDiff } from "./projectFilesApi";
import type { VisibilityPrefs } from "$lib/data/settings.svelte";

type Wire = Record<string, unknown>;

export interface TrashedSession {
  sessionId: string;
  projectKey: string;
  title: string | null;
  path: string | null;
  deletedAt: number;
}

export interface MessagesPage {
  items: SessionMessage[];
  startIndex: number;
  hasMore: boolean;
  earlier: string | null;
  project: string | null;
  contextTokens: number | null;
  cache: PromptCache | null;
  mediaBytes: number | null;
  earlierPrompts: string[];
}

export interface RewindPoint {
  id: string;
  rewindId: string;
  text: string;
  forkOnly: boolean;
  untracked: boolean;
}

export interface RewindPoints {
  points: RewindPoint[];
  earlier: string | null;
}

export interface FileChange extends ProjectDiff {
  first: number;
  text: string;
}

export interface RewindPreview {
  canRewind: boolean;
  error: string | null;
  filesChanged: string[];
  insertions: number;
  deletions: number;
  skippedLinks: number;
  skippedForFailedBackup: number;
}

/** A chat the user always lets write to another one. */
export interface PeerGrant {
  sender: { id: string; name: string };
  receiver: { id: string; name: string };
}

interface RewindWire {
  can_rewind?: boolean;
  error?: string;
  files_changed?: string[];
  insertions?: number;
  deletions?: number;
  skipped_links?: number;
  skipped_for_failed_backup?: number;
}

const toPreview = (data: RewindWire | null): RewindPreview | null =>
  data && {
    canRewind: data.can_rewind === true,
    error: data.error ?? null,
    filesChanged: data.files_changed ?? [],
    insertions: data.insertions ?? 0,
    deletions: data.deletions ?? 0,
    skippedLinks: data.skipped_links ?? 0,
    skippedForFailedBackup: data.skipped_for_failed_backup ?? 0,
  };

export const createSessionsApi = (http: HttpClient) => ({
  async messages(
    sessionId: string,
    project: string,
    limit = 200,
    beforeIndex: number | null = null,
    prefs: VisibilityPrefs | null = null,
    trashed = false,
    until: string | null = null,
  ): Promise<MessagesPage | null> {
    const data = await http.get<{
      items?: Record<string, unknown>[];
      start_index?: number;
      has_more?: boolean | string;
      earlier?: string | null;
      project?: string | null;
      context_tokens?: number;
      cache?: unknown;
      media_bytes?: number;
      earlier_prompts?: string[];
    }>(`/sessions/${sessionId}/messages`, {
      project,
      limit,
      ...(beforeIndex === null ? {} : { before_index: beforeIndex }),
      ...(prefs?.simple === null || prefs === null ? {} : { simple: prefs.simple }),
      ...(prefs?.thinking ? { thinking: prefs.thinking } : {}),
      ...(prefs?.tool_use ? { tool_use: prefs.tool_use } : {}),
      ...(prefs?.file_change ? { file_change: prefs.file_change } : {}),
      ...(prefs?.hooks ? { hooks: prefs.hooks } : {}),
      ...(prefs?.notices ? { notices: prefs.notices } : {}),
      ...(prefs?.compact ? { compact: prefs.compact } : {}),
      ...(prefs?.tokens === null || prefs === null ? {} : { tokens: prefs.tokens }),
      ...(prefs?.timings === null || prefs === null ? {} : { timings: prefs.timings }),
      ...(trashed ? { trashed: true } : {}),
      ...(until ? { until } : {}),
    });
    if (!data) return null;
    return {
      items: (data.items ?? []).map(parseSessionMessage),
      startIndex: data.start_index ?? 0,
      hasMore: data.has_more === true || data.has_more === "true",
      earlier: data.earlier ?? null,
      project: data.project ?? null,
      contextTokens: data.context_tokens ?? null,
      cache: promptCacheOf(data.cache),
      mediaBytes: data.media_bytes ?? null,
      earlierPrompts: Array.isArray(data.earlier_prompts) ? data.earlier_prompts : [],
    };
  },

  async times(sessionId: string, project: string, trashed = false): Promise<number[]> {
    const data = await http.get<{ times?: number[] }>(`/sessions/${sessionId}/times`, trashed ? { project, trashed: "true" } : { project });
    return Array.isArray(data?.times) ? data.times : [];
  },

  async checkpoints(sessionId: string, project: string, until: string | null = null): Promise<RewindPoints> {
    const data = await http.get<{
      points?: Array<{ id?: string; rewind_id?: string; text?: string; untracked?: boolean }>;
      earlier?: string | null;
    }>(
      `/sessions/${sessionId}/checkpoints`,
      until ? { project, until } : { project },
    );
    const points = Array.isArray(data?.points) ? data.points : [];
    return {
      points: points
        .filter((point) => point.id && point.rewind_id)
        .map((point) => ({
          id: point.id!,
          rewindId: point.rewind_id!,
          text: point.text ?? "",
          forkOnly: until !== null,
          untracked: point.untracked === true,
        })),
      earlier: data?.earlier ?? null,
    };
  },

  async findingChange(sessionId: string, project: string, call: string, index: number): Promise<FileChange | null> {
    const data = await http.get<Partial<FileChange>>(`/sessions/${sessionId}/findings/${encodeURIComponent(call)}/${index}/change`, { project });
    if (typeof data?.text !== "string") return null;
    return { first: data.first ?? 1, text: data.text, added: data.added ?? [], removed: data.removed ?? {} };
  },

  async rewindPreview(sessionId: string, project: string, userMessageId: string) {
    return toPreview(
      await http.post<RewindWire>(`/sessions/${sessionId}/rewind/preview`, {
        project,
        user_message_id: userMessageId,
      }),
    );
  },

  async rewind(sessionId: string, project: string, point: RewindPoint, mode: "both" | "conversation") {
    return toPreview(
      await http.post<RewindWire>(`/sessions/${sessionId}/rewind`, {
        project,
        user_message_id: point.id,
        rewind_id: point.rewindId,
        mode,
      }),
    );
  },

  async cancelRewind(sessionId: string): Promise<boolean> {
    return (await http.delete(`/sessions/${sessionId}/rewind`)) !== null;
  },

  async fork(sessionId: string, project: string, upTo: string | null, title: string): Promise<HttpResult<{ session_id?: string }>> {
    return http.call<{ session_id?: string }>("POST", `/sessions/${sessionId}/fork`, undefined, { project, up_to: upTo, title });
  },

  async remove(sessionId: string, project: string): Promise<boolean> {
    return (await http.delete(`/sessions/${sessionId}`, { project })) !== null;
  },

  async closeResident(sessionId: string): Promise<boolean> {
    return (await http.post(`/sessions/${sessionId}/resident/close`, {})) !== null;
  },

  async peerGrants(): Promise<PeerGrant[]> {
    return (await http.get<PeerGrant[]>("/peers/grants")) ?? [];
  },

  async withdrawPeerGrant({ sender, receiver }: PeerGrant): Promise<boolean> {
    return (await http.delete(`/peers/grants/${sender.id}/${receiver.id}`)) !== null;
  },

  async cancelScheduled(sessionId: string, id: string): Promise<boolean> {
    return (await http.delete(`/sessions/${sessionId}/scheduled/${encodeURIComponent(id)}`)) !== null;
  },

  async rename(sessionId: string, project: string, title: string): Promise<boolean> {
    return (await http.post(`/sessions/${sessionId}/rename`, { project, title })) !== null;
  },

  async autoRename(sessionId: string, project: string, account = ""): Promise<string | null> {
    const data = await http.post<{ title?: string }>(`/sessions/${sessionId}/auto-rename`, {
      project,
      account,
    });
    return data?.title ?? null;
  },

  async setColor(sessionId: string, project: string, color: string): Promise<boolean> {
    return (await http.post(`/sessions/${sessionId}/color`, { project, color })) !== null;
  },

  async createCategory(name: string, color: string | null, projectKey: string | null): Promise<ChatCategory | null> {
    const created = await http.post<Wire>("/sessions/categories", { name, color, project_key: projectKey });
    return created ? parseCategory(created) : null;
  },

  async updateCategory(
    id: string,
    patch: { name?: string; color?: string; index?: number; project_key?: string },
  ): Promise<ChatCategory | null> {
    const updated = await http.patch<Wire>(`/sessions/categories/${id}`, patch);
    return updated ? parseCategory(updated) : null;
  },

  async deleteCategory(id: string): Promise<boolean> {
    return (await http.delete(`/sessions/categories/${id}`)) !== null;
  },

  async placeSession(sessionId: string, categoryId: string | null, index: number | null): Promise<boolean> {
    return (await http.post(`/sessions/${sessionId}/category`, { category_id: categoryId, index })) !== null;
  },

  async seedOrder(sessionIds: string[]): Promise<boolean> {
    return (await http.post("/sessions/order", { session_ids: sessionIds })) !== null;
  },

  async deleteProject(projectKey: string): Promise<boolean> {
    return (await http.delete(`/sessions/projects/${projectKey}`)) !== null;
  },

  async removeProject(projectKey: string, path: string): Promise<boolean> {
    return (await http.delete(`/sessions/projects/${projectKey}/listing`, { path })) !== null;
  },

  async trash(): Promise<{ enabled: boolean; items: TrashedSession[] }> {
    const data = await http.get<Wire>("/sessions/trash");
    return {
      enabled: data?.enabled === true,
      items: (Array.isArray(data?.items) ? (data.items as Wire[]) : []).map((item) => ({
        sessionId: typeof item.session_id === "string" ? item.session_id : "",
        projectKey: typeof item.project_key === "string" ? item.project_key : "",
        title: typeof item.title === "string" ? item.title : null,
        path: typeof item.path === "string" ? item.path : null,
        deletedAt: typeof item.deleted_at === "number" ? item.deleted_at : 0,
      })),
    };
  },

  async restoreTrashed(sessionId: string): Promise<boolean> {
    return (await http.post(`/sessions/trash/${sessionId}/restore`)) !== null;
  },

  async purgeTrashed(sessionId: string): Promise<boolean> {
    return (await http.delete(`/sessions/trash/${sessionId}`)) !== null;
  },

  async emptyTrash(): Promise<boolean> {
    return (await http.delete("/sessions/trash")) !== null;
  },

  async addProject(path: string, name: string | null = null): Promise<string | null> {
    const data = await http.post<{ project_key?: string }>("/sessions/projects", { path, name });
    return data?.project_key ?? null;
  },

  async renameProject(projectKey: string, name: string, path: string | null = null): Promise<boolean> {
    return (await http.patch(`/sessions/projects/${projectKey}`, { name, path })) !== null;
  },

  async move(sessionId: string, project: string, cwd: string): Promise<string | null> {
    const data = await http.post<{ project_key?: string }>(`/sessions/${sessionId}/move`, { project, cwd });
    return data?.project_key ?? null;
  },
});

export type SessionsApi = ReturnType<typeof createSessionsApi>;

export const sessionsApi = createSessionsApi(http);
