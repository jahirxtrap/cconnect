import type { AndroidLink } from "./window";

export interface LinkFrame {
  id: string;
  kind: "open" | "message" | "close" | "tap";
  payload: string;
}

const live = new Map<string, NativeSocket>();

let installed = false;
let opened = 0;

const install = () => {
  if (installed) return;
  installed = true;
  window.__cconnectLink = (frames) => {
    for (const frame of frames) live.get(frame.id)?.take(frame);
  };
  window.AndroidLink?.reset();
};

class NativeSocket {
  readyState: number = WebSocket.CONNECTING;
  binaryType = "arraybuffer";
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number; reason: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  ontap: ((session: string) => void) | null = null;

  readonly #id: string;

  constructor(url: string, agent: string, tab: string) {
    install();
    this.#id = `${new URL(url).pathname}#${++opened}`;
    live.set(this.#id, this);
    window.AndroidLink?.open(this.#id, url, agent, tab);
  }

  send(text: string) {
    window.AndroidLink?.send(this.#id, text);
  }

  introduce(text: string) {
    window.AndroidLink?.introduce(this.#id, text);
  }

  describe(subject: string) {
    window.AndroidLink?.describe(this.#id, subject);
  }

  close() {
    this.readyState = WebSocket.CLOSED;
    live.delete(this.#id);
    window.AndroidLink?.close(this.#id);
  }

  take(frame: LinkFrame) {
    if (frame.kind === "open") {
      this.readyState = WebSocket.OPEN;
      this.onopen?.();
      return;
    }
    if (frame.kind === "message") {
      this.onmessage?.({ data: frame.payload });
      return;
    }
    if (frame.kind === "tap") {
      this.ontap?.(frame.payload);
      return;
    }
    this.readyState = WebSocket.CLOSED;
    live.delete(this.#id);
    this.onclose?.({ code: 1006, reason: frame.payload });
  }
}

export const nativeSockets = (): boolean => window.AndroidLink !== undefined;

export const openSocket = (url: string, native: boolean, agent = "", tab = ""): WebSocket =>
  native && nativeSockets() ? (new NativeSocket(url, agent, tab) as unknown as WebSocket) : new WebSocket(url);

export const introduceSocket = (socket: WebSocket, text: string) => {
  if (socket instanceof NativeSocket) socket.introduce(text);
  else socket.send(text);
};

export const describeSocket = (socket: WebSocket | null, subject: string) => {
  if (socket instanceof NativeSocket) socket.describe(subject);
};

export const onSocketTap = (socket: WebSocket, onTap: (session: string) => void) => {
  if (socket instanceof NativeSocket) socket.ontap = onTap;
};

export const nativeNotifications = (...shown: Parameters<AndroidLink["notifications"]>) => {
  window.AndroidLink?.notifications(...shown);
};

export const nativeWithdraw = (chat: string) => window.AndroidLink?.withdraw(chat);

export const nativeAnswered = (chat: string) => window.AndroidLink?.answered(chat);

export const nativeWatched = (sessionIds: string[]) => {
  window.AndroidLink?.watched(JSON.stringify(sessionIds));
};
