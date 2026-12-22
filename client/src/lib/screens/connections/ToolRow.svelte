<script lang="ts">
  import type { ServerTool } from "$lib/data/connectionModels";
  import { formatSize } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import ListRow from "$lib/ui/ListRow.svelte";

  interface Props {
    icon: IconSource;
    title: string;
    tool: ServerTool;
    padding?: string;
    onInstall: () => void;
  }

  const { icon, title, tool, padding, onInstall }: Props = $props();
</script>

<ListRow
  {icon}
  {padding}
  iconClass="text-on-surface-variant"
  {title}
  subtitle={t("TOOL_DOWNLOAD_DETAIL", tool.name, formatSize(tool.download))}
  subtitleLines={2}
>
  {#snippet trailing()}
    <span class="ml-3 flex shrink-0 items-center">
      <ActionButton small text={t("INSTALL")} enabled={!tool.installing} onclick={onInstall} />
    </span>
  {/snippet}
</ListRow>
