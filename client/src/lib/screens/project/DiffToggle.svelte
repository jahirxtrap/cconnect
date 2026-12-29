<script lang="ts" module>
  import type { LineCounts } from "$lib/data/diffLines";
  import type { ProjectDiff } from "$lib/services/projectFilesApi";

  export const diffCounts = (diff: ProjectDiff | null): LineCounts | null => {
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
  import DiffCounts from "$lib/ui/DiffCounts.svelte";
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
    <DiffCounts {...counts} />
  </span>
{/if}
{@render children?.()}
<TooltipIconButton label={t("DIFF")} {active} onclick={onToggle}>
  <FileDiff />
</TooltipIconButton>
