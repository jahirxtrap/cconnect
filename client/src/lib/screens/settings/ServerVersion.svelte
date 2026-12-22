<script lang="ts">
  import ServerCog from "@lucide/svelte/icons/server-cog";
  import { joined } from "$lib/data/format";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { serverUpdates } from "$lib/data/serverUpdate.svelte";
  import { plural, t } from "$lib/i18n/index.svelte";
  import ActionButton from "$lib/ui/ActionButton.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import { PREFERENCE_ICON_SIZE, PREFERENCE_ROW_CLASS } from "$lib/ui/preferenceRow";

  interface Props {
    ready: boolean;
    loading?: boolean;
    flash?: boolean;
  }

  const { ready, loading = false, flash = false }: Props = $props();

  let confirming = $state(false);

  const update = $derived(serverUpdates.current);
  const repo = $derived(update.repo);
  const version = $derived(serverStatus.version?.serverVersion ?? null);
  const versionSummary = $derived(joined(version ? t("VERSION_LABEL", version) : null, repo?.revision));
  const packaged = $derived(repo?.source === "package");
  const updateAvailable = $derived(packaged ? !!repo?.latest : (repo?.behind ?? 0) > 0);
  const serverModified = $derived((repo?.ahead ?? 0) > 0 || repo?.dirty === true);

  const updateLabel = $derived(
    update.updating
      ? t("SERVER_UPDATING")
      : updateAvailable
        ? t("UPDATE_ACTION")
        : update.checking
          ? t("CHECKING_UPDATES")
          : t("CHECK_UPDATES"),
  );
</script>

<div class="{PREFERENCE_ROW_CLASS} {ready ? '' : 'opacity-40'} {flash ? 'flash-highlight' : ''}">
  <ServerCog size={PREFERENCE_ICON_SIZE} class="shrink-0 text-on-surface-variant" />
  <div class="min-w-0 flex-1">
    <p class="truncate text-item-title">{t("SERVER_VERSION")}</p>
    <p class="truncate text-body-sm text-on-surface-variant">
      {ready ? versionSummary : loading ? t("CONNECTING") : t("SERVER_UNAVAILABLE")}
    </p>
    {#if ready && serverStatus.serverOutdated}
      <ErrorText text={t("COMPAT_SERVER_OUTDATED")} />
    {/if}
    {#if updateAvailable}
      <p class="text-body-sm text-accent">
        {packaged ? t("UPDATE_AVAILABLE", repo?.latest ?? "") : plural("SERVER_BEHIND", repo?.behind ?? 0)}
      </p>
    {:else if repo && !repo.ok}
      <p class="text-body-sm text-on-surface-variant">{t("UPDATE_CHECK_FAILED")}</p>
    {:else if (repo?.tracked || packaged) && repo?.ok}
      <p class="text-body-sm text-on-surface-variant">
        {serverModified ? t("SERVER_MODIFIED") : t("UP_TO_DATE")}
      </p>
    {/if}
  </div>
</div>

{#if !repo || repo.tracked || packaged}
  <div class="px-4 py-3">
    <ActionButton
      class="w-full"
      text={updateLabel}
      enabled={ready && !update.checking && !update.updating}
      onclick={() => (updateAvailable ? (confirming = true) : void serverUpdates.check())}
    />
    {#if update.failure}
      <ErrorText text={update.failure} class="mt-2.5" />
    {:else if repo?.message && !repo.ok}
      <ErrorText text={repo.message} class="mt-2.5" />
    {/if}
  </div>
{/if}

{#if confirming}
  <ConfirmDialog
    title={t("UPDATE_ACTION")}
    text={t("SERVER_UPDATE_CONFIRM")}
    confirmLabel={t("UPDATE_ACTION")}
    danger
    onConfirm={() => {
      confirming = false;
      void serverUpdates.run();
    }}
    onDismiss={() => (confirming = false)}
  />
{/if}
