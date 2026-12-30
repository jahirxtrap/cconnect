<script lang="ts">
  import { formatLogTime, MILLIS_PER_SECOND } from "$lib/data/time";
  import { t } from "$lib/i18n/index.svelte";
  import ScrollCard from "$lib/ui/ScrollCard.svelte";
  import { ERROR_LEVELS, monitor } from "./monitor.svelte";

  const levelClass = (level: string) =>
    ERROR_LEVELS.has(level)
      ? "text-red"
      : level === "WARNING"
        ? "text-yellow"
        : "text-on-surface-variant";
</script>

<div class="min-h-0 flex-1 px-(--page-inset) pb-(--page-inset)">
  <ScrollCard follow frame="h-full rounded-lg" class="selectable scrollbar-thin">
    <div class="px-2.5 py-2">
      {#if !monitor.logs.length}
        <p class="text-body-sm text-on-surface-variant">{t("NO_LOGS")}</p>
      {/if}
      {#each monitor.logs as entry (entry.id)}
        <div class="flex gap-3 py-0.5 font-mono text-body-sm">
          <span class="shrink-0 text-faint">{formatLogTime(entry.ts * MILLIS_PER_SECOND)}</span>
          <span class="min-w-0 flex-1 wrap-anywhere whitespace-pre-wrap {levelClass(entry.level)}">{entry.message}</span>
        </div>
      {/each}
    </div>
  </ScrollCard>
</div>
