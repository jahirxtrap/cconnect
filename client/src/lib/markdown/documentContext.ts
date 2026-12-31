import type { Env } from "markdown-it";
import type { LazyLibrary } from "./lazyLibrary.svelte";

export interface Notes {
  defined: ReadonlySet<string>;
  numbers: Map<string, number>;
  uses: Map<string, number>;
  bodies: Map<string, string>;
}

/** What the pieces of one text share while each is read on its own. */
export interface DocumentContext extends Env {
  notes: Notes;
  anchors: Map<string, number>;
  waiting: Set<LazyLibrary<unknown>>;
}

const SPARSE_STORAGE: PropertyDescriptorMap = { 0xfffffffe: { value: undefined, writable: true } };

const ownReferences = (known: Env["references"]): Env["references"] => Object.create(known ?? null, SPARSE_STORAGE);

export const newContext = (defined: ReadonlySet<string>, references: Env["references"]): DocumentContext => ({
  references: ownReferences(references),
  notes: { defined, numbers: new Map(), uses: new Map(), bodies: new Map() },
  anchors: new Map(),
  waiting: new Set(),
});

export const copyContext = (context: DocumentContext): DocumentContext => ({
  ...context,
  references: ownReferences(context.references),
  notes: {
    defined: context.notes.defined,
    numbers: new Map(context.notes.numbers),
    uses: new Map(context.notes.uses),
    bodies: new Map(context.notes.bodies),
  },
  anchors: new Map(context.anchors),
});

export const contextOf = (env: Env | undefined): DocumentContext | null =>
  env && "waiting" in env ? (env as DocumentContext) : null;

/** A library the text needs; while it is not here the text is kept as one to read again. */
export const needed = <T>(library: LazyLibrary<T>, context: DocumentContext): T | null => {
  const value = library.value;
  if (value === null) context.waiting.add(library);
  return value;
};
