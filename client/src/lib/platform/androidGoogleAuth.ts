const WAIT_LIMIT_MS = 300_000;

export const androidGoogleAuth = (): boolean => window.AndroidGoogleAuth?.isAvailable() === true;

export const androidGoogleToken = (interactive: boolean): Promise<string> =>
  new Promise((resolve) => {
    const native = window.AndroidGoogleAuth;
    if (!native) {
      resolve("");
      return;
    }
    let timer: ReturnType<typeof setTimeout> | undefined;
    const finish = (token: string) => {
      clearTimeout(timer);
      delete window.__cconnectGoogleToken;
      resolve(token);
    };
    timer = setTimeout(() => finish(""), WAIT_LIMIT_MS);
    window.__cconnectGoogleToken = finish;
    native.authorize(interactive);
  });
