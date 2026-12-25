import { installFromItem, type InstallRequest } from "$lib/data/installRequest";

export const CCONNECT_LANG = "cconnect";

const MAX_SUGGESTIONS = 3;
const DRAWING_START = /^\s*<svg[\s>]/i;
const SUGGESTION_LINK = "cconnect://suggest/";

export interface Waiting {
  text: string;
  elapsed: string | false;
}

export interface GalleryItem {
  url: string;
  alt?: string;
  poster?: string;
  waiting?: Waiting;
}

export interface PlaylistItem {
  url: string;
  title?: string;
  duration?: number;
}

export type FileItem = Pick<GalleryItem, "url">;

export type SuggestionMode = "send" | "draft";

export interface SuggestionItem {
  text: string;
  mode: SuggestionMode;
}

export interface SuggestionPicker {
  pick: (item: SuggestionItem) => void;
  sends: boolean;
}

type SheetType = "pdf" | "html" | "document";

export type CconnectBlock =
  | { type: "gallery"; items: GalleryItem[] }
  | { type: "playlist"; items: PlaylistItem[] }
  | { type: SheetType; url: string; title?: string }
  | { type: "files"; items: FileItem[] }
  | { type: "suggestions"; items: SuggestionItem[] }
  | { type: "install"; items: InstallRequest[] }
  | { type: "drawing"; svg: string };

const str = (value: unknown): string | undefined =>
  typeof value === "string" && value.trim() ? value : undefined;

const num = (value: unknown): number | undefined =>
  typeof value === "number" && Number.isFinite(value) ? value : undefined;

const items = (value: unknown): Record<string, unknown>[] =>
  Array.isArray(value) ? value.filter((item): item is Record<string, unknown> => !!item && typeof item === "object") : [];

export function suggestionOfLink(link: string): SuggestionItem | null {
  if (!link.startsWith(SUGGESTION_LINK)) return null;
  const [mode, query = ""] = link.slice(SUGGESTION_LINK.length).split("?");
  const text = new URLSearchParams(query).get("text")?.trim();
  return text ? { text, mode: mode === "draft" ? "draft" : "send" } : null;
}

export function parseCconnectBlock(source: string): CconnectBlock | null {
  if (DRAWING_START.test(source)) return { type: "drawing", svg: source };
  let raw: unknown;
  try {
    raw = JSON.parse(source);
  } catch {
    return null;
  }
  if (!raw || typeof raw !== "object") return null;
  const data = raw as Record<string, unknown>;

  switch (data.type) {
    case "gallery": {
      const list = items(data.items).flatMap<GalleryItem>((item) => {
        const url = str(item.url);
        return url ? [{ url, alt: str(item.alt), poster: str(item.poster) }] : [];
      });
      return list.length ? { type: "gallery", items: list } : null;
    }
    case "playlist": {
      const list = items(data.items).flatMap<PlaylistItem>((item) => {
        const url = str(item.url);
        return url ? [{ url, title: str(item.title), duration: num(item.duration) }] : [];
      });
      return list.length ? { type: "playlist", items: list } : null;
    }
    case "pdf":
    case "html":
    case "document": {
      const url = str(data.url);
      return url ? { type: data.type, url, title: str(data.title) } : null;
    }
    case "files": {
      const list = items(data.items).flatMap<FileItem>((item) => {
        const url = str(item.url);
        return url ? [{ url }] : [];
      });
      return list.length ? { type: "files", items: list } : null;
    }
    case "suggestions": {
      const list = Array.isArray(data.items)
        ? data.items.flatMap<SuggestionItem>((item) => {
            const entry = typeof item === "string" ? { text: item } : item;
            if (!entry || typeof entry !== "object") return [];
            const text = str((entry as Record<string, unknown>).text);
            if (!text) return [];
            const mode = str((entry as Record<string, unknown>).mode);
            return [{ text: text.trim(), mode: mode === "draft" ? "draft" : "send" }];
          })
        : [];
      return list.length ? { type: "suggestions", items: list.slice(0, MAX_SUGGESTIONS) } : null;
    }
    case "install": {
      const list = items(data.items).flatMap((item) => installFromItem(item) ?? []);
      return list.length ? { type: "install", items: list } : null;
    }
    default:
      return null;
  }
}
