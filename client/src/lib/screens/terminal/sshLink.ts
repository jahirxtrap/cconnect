import { sshStore, type SshProfile } from "$lib/data/sshStore.svelte";
import type { TerminalHooks, TerminalLink } from "$lib/data/terminalLink";
import { t } from "$lib/i18n/index.svelte";

const RESIZE_DEBOUNCE_MS = 50;
const KEY_CHANGED = "hostkey_changed:";
const ENTER = "\r";
const ESCAPE = "\x1b";
const WARNING = "\x1b[33m";
const RESET = "\x1b[0m";

const changedKey = (error: unknown): string | null => {
  const message = String(error);
  return message.startsWith(KEY_CHANGED) ? message.slice(KEY_CHANGED.length) : null;
};

export const sshLink = (profile: SshProfile, hooks: TerminalHooks, cols: number, rows: number): TerminalLink => {
  const id = crypto.randomUUID();
  const invoker = import("@tauri-apps/api/core");
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  let ready = false;
  let disposed = false;
  let pending: [number, number] | null = null;
  let resizeTimer: ReturnType<typeof setTimeout> | null = null;
  let answer: ((trusted: boolean) => void) | null = null;

  const write = (text: string) => hooks.onData(encoder.encode(text));

  const trustNewKey = (fingerprint: string) =>
    new Promise<boolean>((resolve) => {
      write(`\r\n${WARNING}${t("SSH_KEY_CHANGED", profile.host, fingerprint)}${RESET}\r\n${t("SSH_KEY_TRUST")}\r\n`);
      answer = (trusted) => {
        answer = null;
        resolve(trusted);
      };
    });

  const pushSize = (nextCols: number, nextRows: number) => {
    if (resizeTimer !== null) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      void invoker.then(({ invoke }) => invoke("ssh_resize", { id, cols: nextCols, rows: nextRows }));
    }, RESIZE_DEBOUNCE_MS);
  };

  const start = async () => {
    const { Channel, invoke } = await invoker;
    let announced = false;
    const receive = (chunk: ArrayBuffer) => {
      if (disposed) return;
      if (!chunk.byteLength) {
        hooks.onStatus("closed");
        return;
      }
      if (!announced) {
        announced = true;
        hooks.onStatus("connected");
      }
      hooks.onData(new Uint8Array(chunk));
    };

    const connect = (trusted: string | null) =>
      invoke<string | null>("ssh_connect", {
        id,
        profile: { host: profile.host, port: profile.port, user: profile.user, password: profile.password },
        trusted,
        cols,
        rows,
        output: new Channel(receive),
      });

    let detected: string | null;
    try {
      detected = await connect(null);
    } catch (error) {
      const fingerprint = changedKey(error);
      if (fingerprint === null || !(await trustNewKey(fingerprint)) || disposed) {
        hooks.onStatus("failed");
        return;
      }
      try {
        detected = await connect(fingerprint);
      } catch {
        hooks.onStatus("failed");
        return;
      }
    }
    if (detected && detected !== profile.os) sshStore.upsert({ ...profile, os: detected });
    if (disposed) {
      void invoke("ssh_close", { id });
      return;
    }
    ready = true;
    const [nextCols, nextRows] = pending ?? [cols, rows];
    pending = null;
    pushSize(nextCols, nextRows);
  };

  void start();

  return {
    send: (data) => {
      if (answer) {
        const typed = decoder.decode(data);
        if (typed.includes(ENTER)) answer(true);
        else if (typed.includes(ESCAPE)) answer(false);
        return;
      }
      if (ready) void invoker.then(({ invoke }) => invoke("ssh_send", { id, data: Array.from(data) }));
    },
    resize: (nextCols, nextRows) => {
      if (!ready) {
        pending = [nextCols, nextRows];
        return;
      }
      pushSize(nextCols, nextRows);
    },
    activate: () => {},
    close: () => {
      disposed = true;
      ready = false;
      answer?.(false);
      if (resizeTimer !== null) clearTimeout(resizeTimer);
      void invoker.then(({ invoke }) => invoke("ssh_close", { id }));
    },
  };
};
