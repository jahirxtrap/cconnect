<script lang="ts">
  import type { Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import EmptyState from "./EmptyState.svelte";
  import { fileIcon } from "./fileIcons";

  interface Props {
    filename: string;
    detail?: string | null;
    class?: string;
    action?: Snippet;
  }

  const { filename, detail = null, class: className = "", action }: Props = $props();
</script>

<EmptyState icon={fileIcon(filename)} text={t("FILE_UNAVAILABLE")} {detail} class={className} {action} />
