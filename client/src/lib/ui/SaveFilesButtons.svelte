<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import { downloadAllShared, saveSharedItemsAs, type SharedItem } from "$lib/services/sharedFiles";
  import Button from "./Button.svelte";

  interface Props {
    files: SharedItem[];
  }

  const { files }: Props = $props();
</script>

<div class="flex flex-wrap gap-2">
  <Button variant="outlined" small onclick={() => void downloadAllShared(files)}>
    {t("SAVE")}
  </Button>
  <Button variant="outlined" small onclick={() => void saveSharedItemsAs(files)}>
    {t("SAVE_AS")}
  </Button>
</div>
