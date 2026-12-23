import { NO_LINK, type TerminalHooks, type TerminalLink } from "$lib/data/terminalLink";
import { backend, socketUrlOf, type Profile } from "./backend.svelte";
import { generationOf } from "./chatSocket";

export const localLink = (
  sessionId: string,
  key: string,
  hooks: TerminalHooks,
  cols: number,
  rows: number,
  profile: Profile = backend.active,
): TerminalLink => {
  const url = socketUrlOf(profile, `/terminal/sessions/${sessionId}/ws`);
  if (!url) {
    hooks.onStatus("failed");
    return NO_LINK;
  }

  let attached = false;
  let exited = false;
  let disposed = false;
  let pending: [number, number] | null = null;
  let claimed = false;
  const socket = new WebSocket(url);
  socket.binaryType = "arraybuffer";

  const post = (payload: unknown) => {
    if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(payload));
  };

  socket.onopen = () => post({ key, cols, rows, active: false });

  socket.onmessage = (event) => {
    if (typeof event.data !== "string") {
      hooks.onData(new Uint8Array(event.data as ArrayBuffer));
      return;
    }
    let payload: { type?: string; session?: string | null; reopen?: boolean; cols?: number; rows?: number } & Parameters<
      typeof generationOf
    >[0];
    try {
      payload = JSON.parse(event.data) as typeof payload;
    } catch {
      return;
    }
    if (payload.session && (payload.type === "attached" || payload.type === "session")) hooks.onSession?.(payload.session);
    if (payload.type === "generation") hooks.onGeneration?.({ ...generationOf(payload), reopen: payload.reopen === true });
    if ((payload.type === "attached" || payload.type === "size") && payload.cols && payload.rows) {
      hooks.onSize?.(payload.cols, payload.rows);
    }
    if (payload.type === "attached") {
      attached = true;
      hooks.onStatus("connected");
      if (pending) {
        post({ type: "resize", cols: pending[0], rows: pending[1] });
        pending = null;
      }
      if (claimed) post({ type: "active" });
      return;
    }
    if (payload.type !== "exit") return;
    exited = true;
    hooks.onStatus("closed");
  };

  socket.onclose = () => {
    if (!disposed && !exited) hooks.onStatus("failed");
  };

  socket.onerror = () => {
    if (!disposed && !exited) hooks.onStatus("failed");
  };

  return {
    send: (data) => {
      if (attached && socket.readyState === WebSocket.OPEN) socket.send(data);
    },
    resize: (nextCols, nextRows) => {
      if (!attached) {
        pending = [nextCols, nextRows];
        return;
      }
      post({ type: "resize", cols: nextCols, rows: nextRows });
    },
    activate: () => {
      claimed = !attached;
      if (attached) post({ type: "active" });
    },
    suggest: (text) => post({ type: "suggest", text }),
    close: () => {
      disposed = true;
      socket.close(1000);
    },
  };
};
