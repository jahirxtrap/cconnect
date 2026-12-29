interface NativeCalls {
  share: [payload: string, opened: boolean];
  link: [link: string];
  open: [chat: string];
  return: [tab: string];
}

const handlers = new Map<string, (values: unknown[]) => void>();

const deliver = (name: string) => {
  const waiting = JSON.parse(window.AndroidCalls?.take(name) ?? "[]") as unknown[][];
  for (const values of waiting) handlers.get(name)?.(values);
};

export const onNativeCall = <Name extends keyof NativeCalls>(name: Name, handler: (...values: NativeCalls[Name]) => void) => {
  handlers.set(name, (values) => handler(...(values as NativeCalls[Name])));
  window.__cconnectCalls = () => [...handlers.keys()].forEach(deliver);
  queueMicrotask(() => deliver(name));
};
