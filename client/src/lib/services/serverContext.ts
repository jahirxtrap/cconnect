import { getContext, setContext } from "svelte";
import { backend, type Profile } from "./backend.svelte";
import type { FileChange } from "./sessionsApi";

type FileLinks = (href: string) => string | null;

const SERVER = Symbol("server");
const SHARED_FOLDER = Symbol("shared-folder");
type FindingChanges = (call: string, index: number) => Promise<FileChange | null>;

const FILE_LINKS = Symbol("file-links");
const FINDING_CHANGES = Symbol("finding-changes");

export const provideServer = (read: () => Profile) => setContext(SERVER, read);

export const contextServer = (): (() => Profile) =>
  getContext<(() => Profile) | undefined>(SERVER) ?? (() => backend.active);

export const provideSharedFolder = (read: () => string) => setContext(SHARED_FOLDER, read);

export const contextSharedFolder = (): (() => string) =>
  getContext<(() => string) | undefined>(SHARED_FOLDER) ?? (() => "");

/** Where the file a text links to is served, for a text that is not in a file itself. */
export const provideFileLinks = (find: FileLinks) => setContext(FILE_LINKS, find);

export const contextFileLinks = (): FileLinks => getContext<FileLinks | undefined>(FILE_LINKS) ?? (() => null);

export const provideFindingChanges = (find: FindingChanges) => setContext(FINDING_CHANGES, find);

export const contextFindingChanges = (): FindingChanges =>
  getContext<FindingChanges | undefined>(FINDING_CHANGES) ?? (() => Promise.resolve(null));
