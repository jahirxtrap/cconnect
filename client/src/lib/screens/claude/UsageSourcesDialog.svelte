<script lang="ts">
  import { USAGE_KINDS, USAGE_SPANS, type UsageSources } from "$lib/data/usageWindows";
  import { t } from "$lib/i18n/index.svelte";
  import { claudeApi } from "$lib/services/claudeApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_HEADED_STATE_CLASS, DIALOG_PAGE_CLASS, DIALOG_STATE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import MetricBar from "$lib/ui/MetricBar.svelte";
  import { viewportScrollbar } from "$lib/ui/scrollbar";
  import { SECTION_LABEL_CLASS } from "$lib/ui/sectionLabel";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";
  import TabPager, { TAB_PAGE_CLASS } from "$lib/ui/TabPager.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();

  const SPAN_LABELS: Record<(typeof USAGE_SPANS)[number], string> = { day: "USAGE_SPAN_DAY", week: "USAGE_SPAN_WEEK" };
  const KIND_LABELS: Record<(typeof USAGE_KINDS)[number], string> = {
    models: "SERVER_CLIENT_MODELS",
    mcp_servers: "MCP_SERVERS",
    plugins: "PLUGINS",
    skills: "SKILLS",
    agents: "CLAUDE_AGENTS",
  };

  let span = $state(0);
  let sources = $state<UsageSources | null | undefined>(undefined);

  void claudeApi.usageSources().then((found) => (sources = found));
</script>

<CompactDialog title={t("USAGE_SOURCES")} description={t("USAGE_SOURCES_SUMMARY")} {onDismiss} paged>
  {#snippet header()}
    <SegmentedButtons
      options={USAGE_SPANS.map((key) => t(SPAN_LABELS[key]))}
      selected={span}
      onSelect={(index) => (span = index)}
      fill
    />
  {/snippet}
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  {#if !sources}
    <EmptyState loading={sources === undefined} text={t("USAGE_FAILED")} class={DIALOG_HEADED_STATE_CLASS} />
  {:else}
    {const found = $derived(sources)}
    <TabPager selected={span} onSelect={(index) => (span = index)} class="mt-3 min-h-0">
      {#each USAGE_SPANS as key (key)}
        {const kinds = $derived(USAGE_KINDS.filter((kind) => found[key][kind].length))}
        <div {@attach viewportScrollbar} class="{TAB_PAGE_CLASS} {DIALOG_PAGE_CLASS} gap-5">
          {#each kinds as kind (kind)}
            <div class="flex shrink-0 flex-col gap-3">
              <p class={SECTION_LABEL_CLASS}>{t(KIND_LABELS[kind])}</p>
              {#each found[key][kind] as row (row.key)}
                <MetricBar title={row.label} subtitle="" percent={row.percent} alert={false} />
              {/each}
            </div>
          {:else}
            <EmptyState text={t("NO_USAGE_DATA")} class={DIALOG_STATE_CLASS} />
          {/each}
        </div>
      {/each}
    </TabPager>
  {/if}
</CompactDialog>
