<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import { openSharedExternally } from "$lib/services/sharedFiles";
  import Button from "$lib/ui/Button.svelte";

  interface Props {
    url: string;
    filename: string;
  }

  const { url, filename }: Props = $props();
</script>

<Button variant="outlined" onclick={() => openSharedExternally(url, filename)}>{t("OPEN_EXTERNALLY")}</Button>
