import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { isDesktop } from "$lib/platform";

export interface EngineMessage {
  event: string;
  payload: unknown;
}

const handlers = new Map<string, (payload: unknown) => void>();

export const deviceBrowsing = isDesktop || !!window.AndroidBrowser;

export const browserCall = <T = void>(command: string, args: Record<string, unknown> = {}): Promise<T> => {
  const android = window.AndroidBrowser;
  if (!android) return invoke<T>(command, args);
  try {
    return Promise.resolve(JSON.parse(android.call(command, JSON.stringify(args))) as T);
  } catch (error) {
    return Promise.reject(error);
  }
};

export const browserListen = <T>(event: string, handler: (payload: T) => void) => {
  if (!window.AndroidBrowser) {
    void listen<T>(event, (message) => handler(message.payload));
    return;
  }
  handlers.set(event, handler as (payload: unknown) => void);
  window.__cconnectBrowser = (message) => handlers.get(message.event)?.(message.payload);
};
