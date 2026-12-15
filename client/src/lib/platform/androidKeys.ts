interface AndroidKeysBridge {
  raw: (on: boolean) => void;
}

const bridge = (window as unknown as { AndroidKeys?: AndroidKeysBridge }).AndroidKeys;

export const rawKeys = (on: boolean) => bridge?.raw(on);
