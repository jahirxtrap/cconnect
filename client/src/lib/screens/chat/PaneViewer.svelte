<script lang="ts">
  import type { Snippet } from "svelte";
  import { closeViewer } from "$lib/app/openViewing";
  import { viewer } from "$lib/app/viewer.svelte";
  import PaneSurface from "./PaneSurface.svelte";
  import type { PaneRole } from "./tabs.svelte";
  import ViewingContent from "./ViewingContent.svelte";

  interface Props {
    role: PaneRole;
    children: Snippet;
  }

  const { role, children }: Props = $props();

  const placed = $derived(viewer.at(role));
</script>

<div class="relative flex min-h-0 flex-1 flex-col">
  <div class="contents {placed ? 'invisible' : ''}" inert={placed !== null}>
    {@render children()}
  </div>
  {#if placed}
    <div class="absolute inset-0 z-20 flex flex-col">
      <PaneSurface {role}>
        <ViewingContent
          viewing={placed.viewing}
          embedded
          onChange={(viewing) => viewer.put(role, { ...placed, viewing })}
          onClose={() => closeViewer(role)}
        />
      </PaneSurface>
    </div>
  {/if}
</div>
