import type { ChatMessage } from "$lib/data/chatModels";
import { startsOpen } from "./toolRuns";

export type BlockKey = number | string;

/** Where a script keeps whether it shows everything it did, open or not. */
export const wholeKey = ({ toolUseId, id }: ChatMessage): BlockKey => `whole:${toolUseId ?? id}`;

export class BlockExpansion {
  #open = $state<Record<BlockKey, boolean>>({});

  get open(): Readonly<Record<BlockKey, boolean>> {
    return this.#open;
  }

  isOpen(key: BlockKey, unset = false) {
    return this.#open[key] ?? unset;
  }

  shows(row: ChatMessage) {
    return this.isOpen(row.id, startsOpen(row));
  }

  set(key: BlockKey, open: boolean) {
    this.#open[key] = open;
  }

  hold(key: BlockKey, open: boolean) {
    this.#open[key] ??= open;
  }

  clear() {
    this.#open = {};
  }
}
