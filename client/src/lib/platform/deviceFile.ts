interface FilesBridge {
  upload: (id: string, file: string, url: string, headers: string) => void;
  cancel: (id: string) => void;
  release: (file: string) => void;
}

interface Report {
  id: string;
  sent?: number;
  status?: number;
  body?: string;
}

interface Source {
  id: string;
  url: string;
}

export interface UploadAnswer {
  status: number;
  body: string;
}

const host = window as unknown as { AndroidFiles?: FilesBridge; __cconnectUpload?: (report: Report) => void };
const uploads = new Map<string, (report: Report) => void>();
const unreachable = new FinalizationRegistry<string>((id) => host.AndroidFiles?.release(id));

host.__cconnectUpload = (report) => uploads.get(report.id)?.(report);

export const fetchedFile = async (url: string, name: string, type: string): Promise<File> => {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status}`);
  return new File([await response.blob()], name, { type });
};

export class DeviceFile {
  readonly #source: Source;

  constructor(
    readonly name: string,
    readonly type: string,
    readonly size: number,
    source: Source,
  ) {
    this.#source = source;
  }

  static received(name: string, type: string, size: number, source: Source): DeviceFile {
    unreachable.register(source, source.id);
    return new DeviceFile(name, type, size, source);
  }

  renamed(name: string): DeviceFile {
    return new DeviceFile(name, this.type, this.size, this.#source);
  }

  content(): Promise<File> {
    return fetchedFile(this.#source.url, this.name, this.type);
  }

  send(
    url: string,
    headers: Record<string, string>,
    onProgress: (value: number) => void,
    signal?: AbortSignal,
  ): Promise<UploadAnswer | null> {
    return new Promise((resolve) => {
      const id = crypto.randomUUID();
      const settle = (answer: UploadAnswer | null) => {
        uploads.delete(id);
        resolve(answer);
      };
      uploads.set(id, ({ sent, status, body = "" }) => {
        if (sent !== undefined) onProgress(sent / this.size);
        else settle(status === undefined ? null : { status, body });
      });
      signal?.addEventListener(
        "abort",
        () => {
          host.AndroidFiles?.cancel(id);
          settle(null);
        },
        { once: true },
      );
      host.AndroidFiles?.upload(id, this.#source.id, url, JSON.stringify(headers));
    });
  }
}

export type LocalFile = File | DeviceFile;

export const contentOf = async (file: LocalFile): Promise<File> => (file instanceof DeviceFile ? file.content() : file);
