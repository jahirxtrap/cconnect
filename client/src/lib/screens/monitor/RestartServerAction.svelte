<script lang="ts">
  import ServerCog from "@lucide/svelte/icons/server-cog";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import RestartServerDialog from "$lib/screens/settings/RestartServerDialog.svelte";
  import { systemApi } from "$lib/services/systemApi";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  let restartOpen = $state(false);
</script>

<TooltipIconButton
  label={t("RESTART_SERVER")}
  enabled={serverStatus.online}
  onclick={() => (restartOpen = true)}
>
  <ServerCog />
</TooltipIconButton>

{#if restartOpen}
  <RestartServerDialog
    onConfirm={() => {
      restartOpen = false;
      void systemApi.restart();
    }}
    onDismiss={() => (restartOpen = false)}
  />
{/if}
