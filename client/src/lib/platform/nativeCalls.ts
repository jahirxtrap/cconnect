interface NativeCalls {
  share: [payload: string, opened: boolean];
  link: [link: string];
  open: [chat: string];
  return: [tab: string];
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
