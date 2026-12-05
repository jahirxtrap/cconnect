<script lang="ts">
  import Download from "@lucide/svelte/icons/download";
  import { appUpdate } from "$lib/data/appUpdate.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import HeaderListMenu from "$lib/screens/chat/HeaderListMenu.svelte";
  import { releaseNotes } from "$lib/services/githubApi";
  import { updater } from "$lib/services/updater.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import ChangelogDialog from "$lib/ui/ChangelogDialog.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";

  let changelogOpen = $state(false);

  const version = $derived(appUpdate.release?.tag.replace(/^v/, "") ?? "");

  const start = () => {
    if (!appUpdate.downloading && !updater.pending) appUpdate.act();
  };
</script>

{#if appUpdate.offered}
  <HeaderListMenu
    label={t("APP_UPDATE_AVAILABLE")}
    count={version}
    tip={version ? t("UPDATE_AVAILABLE", version) : t("APP_UPDATE_AVAILABLE")}
    onOpen={start}
    compact
    peek={appUpdate.peek.shown}
  >
    {#snippet trigger()}
      <Download size={16} class="text-accent" />
    {/snippet}
    <div class="flex w-72 flex-col gap-2.5 px-2.5 pt-1 pb-2.5">
      {#if updater.progress !== null}
        <LinearProgress value={updater.progress} />
      {/if}
      <div class="flex gap-2">
        <ActionButton class="flex-1" text={t("CHANGELOG")} enabled={!!version} onclick={() => (changelogOpen = true)} />
        <ActionButton class="flex-1" text={appUpdate.label} onclick={() => appUpdate.act()} />
      </div>
    </div>
  </HeaderListMenu>
{/if}

{#if changelogOpen}
  <ChangelogDialog load={() => releaseNotes(version)} onDismiss={() => (changelogOpen = false)} />
{/if}
