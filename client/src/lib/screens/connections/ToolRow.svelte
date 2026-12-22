<script lang="ts">
  import Download from "@lucide/svelte/icons/download";
  import type { ServerTool } from "$lib/data/connectionModels";
  import { formatSize } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import type { IconSource } from "$lib/ui/icons";

  interface Props {
    icon: IconSource;
    title: string;
    tool: ServerTool;
    onInstall: () => void;
  }

  const { icon, title, tool, onInstall }: Props = $props();
</script>

<ListRow
  {icon}
  iconClass="text-on-surface-variant"
  {title}
  subtitle={t("TOOL_DOWNLOAD_DETAIL", tool.name, formatSize(tool.download))}
  subtitleLines={2}
>
  {#snippet trailing()}
    <TooltipIconButton label={t("INSTALL")} enabled={!tool.installing} needsServer onclick={onInstall}>
      <Download />
    </TooltipIconButton>
  {/snippet}
</ListRow>
