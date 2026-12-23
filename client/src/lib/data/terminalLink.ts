import type { Generation } from "$lib/services/chatSocket";

export type TerminalStatus = "connecting" | "connected" | "closed" | "failed";

export type TerminalGeneration = Generation & { reopen: boolean };

export interface TerminalHooks {
  onData: (bytes: Uint8Array) => void;
  onStatus: (status: TerminalStatus) => void;
  onSession?: (session: string) => void;
  onGeneration?: (generation: TerminalGeneration) => void;
  onSize?: (cols: number, rows: number) => void;
}

export interface TerminalLink {
  send: (data: Uint8Array<ArrayBuffer>) => void;
  resize: (cols: number, rows: number) => void;
  activate: () => void;
  suggest?: (text: string) => void;
  close: () => void;
}

export type TerminalConnector = (hooks: TerminalHooks, cols: number, rows: number) => TerminalLink;

export const NO_LINK: TerminalLink = { send: () => {}, resize: () => {}, activate: () => {}, close: () => {} };
