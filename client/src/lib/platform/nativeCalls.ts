import type { Wire } from "$lib/data/wire";
import type { Raised } from "$lib/services/notifier.svelte";

export interface NoticedChat {
  chat: string;
  url: string;
  session: Wire | null;
}

interface NativeCalls {
  share: [payload: string, opened: boolean];
  link: [link: string];
  open: [chat: string];
  return: [tab: string];
  notice: [notice: { key: string; action: string | null; raised: Raised } | NoticedChat];
}

const handlers = new Map<string, (values: unknown[]) => void>();

const ask = (name: string) => window.AndroidCalls?.postMessage(name);

const deliver = ({ data }: { data: string }) => {
  const [name, waiting] = JSON.parse(data) as [string, unknown[][]];
  for (const values of waiting) handlers.get(name)?.(values);
};

export const onNativeCall = <Name extends keyof NativeCalls>(name: Name, handler: (...values: NativeCalls[Name]) => void) => {
  if (!window.AndroidCalls) return;
  handlers.set(name, (values) => handler(...(values as NativeCalls[Name])));
  window.AndroidCalls.onmessage = deliver;
  window.__cconnectCalls = () => [...handlers.keys()].forEach(ask);
  ask(name);
};
