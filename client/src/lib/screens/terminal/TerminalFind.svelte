<script lang="ts">
  import type { SearchAddon } from "@xterm/addon-search";
  import FindBar, { type FindResult } from "$lib/ui/FindBar.svelte";
  import { lastFind } from "$lib/ui/lastFind";
  import { searchDecorations } from "./theme";

  interface Props {
    search: SearchAddon;
    request: number;
    onClose: () => void;
  }

  const { search, request, onClose }: Props = $props();

  let card = $state<HTMLDivElement | null>(null);
  let query = $state(lastFind.query);
  let found = $state<FindResult | null>(null);

  const step = (forward: boolean, incremental = false) => {
    if (!query || !card) return;
    const options = { incremental, decorations: searchDecorations(card) };
    if (forward) search.findNext(query, options);
    else search.findPrevious(query, options);
  };

  const edit = (value: string) => {
    query = lastFind.query = value;
    if (value) step(true, true);
    else {
      search.clearDecorations();
      found = null;
    }
  };

  $effect(() => {
    const results = search.onDidChangeResults(({ resultIndex, resultCount }) => {
      found = { index: resultIndex, count: resultCount };
    });
    return () => {
      results.dispose();
      search.clearDecorations();
    };
  });
</script>

<FindBar
  bind:card
  {query}
  {found}
  {request}
  onQuery={edit}
  onStep={(forward) => step(forward)}
  {onClose}
  class="absolute top-3 right-3.5 z-10"
/>
