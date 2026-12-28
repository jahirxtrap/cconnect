import type { Profile } from "$lib/services/backend.svelte";
import { uploadAttachment } from "$lib/services/uploadApi";
import type { Attachment } from "./state.svelte";

export class Upload {
  progress = $state(0);

  readonly #abort = new AbortController();

  constructor(
    readonly files: Attachment[],
    private readonly dir: string,
    private readonly environment: Profile,
  ) {}

  get paths(): string[] {
    return this.files.map((item) => item.path ?? `${this.dir}/${item.name}`);
  }

  get cancelled(): boolean {
    return this.#abort.signal.aborted;
  }

  cancel() {
    this.#abort.abort();
  }

  async run(): Promise<string[] | null> {
    const total = this.files.reduce((sum, item) => sum + (item.file?.size ?? 0), 0);
    const paths: string[] = [];
    let sent = 0;
    for (const { file, path, name } of this.files) {
      if (path !== undefined) {
        paths.push(path);
        continue;
      }
      const before = sent;
      const saved = await uploadAttachment(
        file,
        (value) => (this.progress = total ? (before + value * file.size) / total : value),
        this.environment,
        `${this.dir}/${name}`,
        this.#abort.signal,
      );
      if (saved === null) return null;
      sent += file.size;
      paths.push(saved);
    }
    return paths;
  }
}
