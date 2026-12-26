<script lang="ts" module>
  import type { ProjectDiff } from "$lib/services/projectFilesApi";

  export interface DiffCounts {
    added: number;
    removed: number;
  }

  export const diffCounts = (diff: ProjectDiff | null): DiffCounts | null => {
    if (!diff) return null;
    const added = diff.added.length;
    const removed = Object.values(diff.removed).reduce((total, lines) => total + lines.length, 0);
    return added || removed ? { added, removed } : null;
  };
</script>

<script lang="ts">
  import FileDiff from "@lucide/svelte/icons/file-diff";
  import type { Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    diff: ProjectDiff | null;
    active: boolean;
    onToggle: () => void;
    children?: Snippet;
  }

  const { diff, active, onToggle, children }: Props = $props();

  const counts = $derived(diffCounts(diff));
</script>

{#if counts}
  <span class="flex shrink-0 items-center gap-2 px-1 font-mono text-caption">
    {#if counts.added}<span class="text-green">+{counts.added}</span>{/if}
    {#if counts.removed}<span class="text-red">-{counts.removed}</span>{/if}
  </span>
{/if}
{@render children?.()}
<TooltipIconButton label={t("DIFF")} {active} onclick={onToggle}>
  <FileDiff />
</TooltipIconButton>
