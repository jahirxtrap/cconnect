<script lang="ts">
  import { untrack } from "svelte";
  import { pick } from "$lib/data/pick";
  import { t } from "$lib/i18n/index.svelte";
  import type { McpTool } from "$lib/services/capabilitiesApi";
  import type { SettingsPatch, SettingsSnapshot } from "$lib/services/settingsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    tools: McpTool[];
    snapshot: SettingsSnapshot;
    onConfirm: (patch: SettingsPatch) => void;
    onDismiss: () => void;
  }

  const { tools, snapshot, onConfirm, onDismiss }: Props = $props();

  const draft = $state(untrack(() => pick(snapshot, "browserView", "suggestions", "drawings")));

  let hidden = $state(
    untrack(() => new Set(snapshot.mcpDisabled.split(",").map((name) => name.trim()).filter(Boolean))),
  );

  interface Entry {
    key: string;
    title: string;
    summary: string | null;
    names: string[];
  }

  const entries = $derived.by(() => {
    const list: Entry[] = [];
    const groups = new Map<string, Entry>();
    for (const tool of tools) {
      if (!tool.group) {
        list.push({ key: tool.name, title: tool.name, summary: tool.description || null, names: [tool.name] });
        continue;
      }
      const existing = groups.get(tool.group);
      if (existing) {
        existing.names.push(tool.name);
        continue;
      }
      const entry: Entry = {
        key: tool.group,
        title: tool.group,
        summary: tool.groupDescription || null,
        names: [tool.name],
      };
      groups.set(tool.group, entry);
      list.push(entry);
    }
    return list;
  });

  const toggle = (names: string[], enabled: boolean) => {
    const next = new Set(hidden);
    for (const name of names) {
      if (enabled) next.delete(name);
      else next.add(name);
    }
    hidden = next;
  };
</script>

<CompactDialog title={t("TOOLS")} onDismiss={onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm({ ...draft, mcpDisabled: [...hidden].join(",") })}>{t("SAVE")}</Button>
  {/snippet}
  <SwitchRow
    title={t("BROWSER_VIEW")}
    summary={t("BROWSER_VIEW_DESC")}
    checked={draft.browserView}
    onChange={(value) => (draft.browserView = value)}
  />
  <SwitchRow
    title={t("SUGGESTIONS")}
    summary={t("SUGGESTIONS_DESC")}
    checked={draft.suggestions}
    onChange={(value) => (draft.suggestions = value)}
  />
  <SwitchRow
    title={t("DRAWINGS")}
    summary={t("DRAWINGS_DESC")}
    checked={draft.drawings}
    onChange={(value) => (draft.drawings = value)}
  />
  <div class="h-2"></div>
  {#if tools.length}
    <p class="mb-2 text-body-sm text-on-surface-variant">{t("MCP_TOOLS_DESC")}</p>
    {#each entries as entry (entry.key)}
      <SwitchRow
        title={entry.title}
        summary={entry.summary}
        checked={entry.names.some((name) => !hidden.has(name))}
        onChange={(value) => toggle(entry.names, value)}
      />
    {/each}
  {:else}
    <EmptyState text={t("MCP_TOOLS_EMPTY")} class="py-6" />
  {/if}
</CompactDialog>
