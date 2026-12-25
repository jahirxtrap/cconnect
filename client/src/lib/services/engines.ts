import { invoke } from "@tauri-apps/api/core";

const CARRIED = "engine:";

let root: Promise<string> | null = null;

/** A script of the app that runs one of theirs, keeping what it is told until that one listens. */
const starterOf = (address: string): string =>
  URL.createObjectURL(
    new Blob(
      [
        `URL.revokeObjectURL(import.meta.url);
        const early = [];
        const hold = (event) => early.push(event);
        addEventListener("message", hold);
        import(${JSON.stringify(address)}).then(
          () => {
            removeEventListener("message", hold);
            for (const { data, ports } of early) dispatchEvent(new MessageEvent("message", { data, ports }));
          },
          (error) => setTimeout(() => { throw error; }),
        );`,
      ],
      { type: "text/javascript" },
    ),
  );

/** Lets the workers of the libraries start, which no page may do with a script of another address. */
const allowWorkers = (served: string) => {
  const Native = window.Worker;
  window.Worker = class extends Native {
    constructor(url: string | URL, options?: WorkerOptions) {
      const address = String(url);
      const theirs = address.startsWith(`${served}/`);
      super(theirs ? starterOf(address) : url, theirs ? { ...options, type: "module" } : options);
    }
  };
};

const open = (): Promise<string> => {
  if (!root) {
    root = invoke<string>("engines_open").then((served) => {
      allowWorkers(served);
      return served;
    });
    root.catch(() => (root = null));
  }
  return root;
};

/** Where a file of the heavy libraries is read from, the ones an app carries at a local address. */
export const engineUrl = async (address: string): Promise<string> =>
  address.startsWith(CARRIED) ? `${await open()}/${address.slice(CARRIED.length)}` : new URL(address, location.href).href;

export const loadEngine = async (address: string) => import(/* @vite-ignore */ await engineUrl(address));
