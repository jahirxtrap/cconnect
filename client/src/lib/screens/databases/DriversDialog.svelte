<script lang="ts">
  import Download from "@lucide/svelte/icons/download";
  import Plug from "@lucide/svelte/icons/plug";
  import Trash from "@lucide/svelte/icons/trash";
  import { untrack } from "svelte";
  import { databaseFailureText, engineLabel, type DatabaseEngine } from "$lib/data/databaseModels";
  import { formatList, formatSize, joined } from "$lib/data/format";
  import { GatedRequest } from "$lib/data/gatedRequest.svelte";
  import type { KeyGate } from "$lib/data/keyGate.svelte";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { databases } from "$lib/services/databases.svelte";
  import { createDatabasesApi, type DatabaseOutcome } from "$lib/services/databasesApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_SECTIONS_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import IconTile from "$lib/ui/IconTile.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    gate: KeyGate;
    onDismiss: () => void;
  }

  const { gate, onDismiss }: Props = $props();

  interface Driver {
    key: string;
    engine: DatabaseEngine;
    title: string;
    engines: string;
  }

  const api = createDatabasesApi(() => backend.active);

  let removing = $state<Driver | null>(null);

  const request = new GatedRequest(untrack(() => gate), databaseFailureText);
  const busy = $derived(request.busy);
  const failed = $derived(request.failure);

  const profile = $derived(backend.active);
  const list = $derived(databases.stateOf(profile));
  const drivers = $derived.by(() => {
    const grouped = new Map<string, DatabaseEngine[]>();
    for (const engine of list?.engines ?? []) {
      if (engine.form === "url") continue;
      const key = engine.packages.join(" ") || engine.id;
      grouped.set(key, [...(grouped.get(key) ?? []), engine]);
    }
    return [...grouped].map(([key, members]): Driver => ({
      key,
      engine: members[0],
      title: members[0].packages.join(" ") || engineLabel(members[0], members[0].id),
      engines: members[0].packages.length ? formatList(members.map((member) => engineLabel(member, member.id))) : t("DATABASE_DRIVER_BUILTIN"),
    }));
  });
  const installed = $derived(drivers.filter((driver) => driver.engine.installed));
  const offered = $derived(drivers.filter((driver) => !driver.engine.installed));

  const act = async (action: (key: string) => Promise<DatabaseOutcome<DatabaseEngine[]>>) => {
    const result = await request.hold(action);
    if (result.ok) databases.adoptEngines(request.profile, result.value);
  };

  const uninstall = (driver: Driver) => {
    removing = null;
    return act((key) => api.uninstall(driver.engine.id, key));
  };
</script>

{#snippet progress()}
  <LinearProgress />
{/snippet}

{#snippet tile()}
  <IconTile icon={Plug} />
{/snippet}

<CompactDialog
  title={t("DATABASE_DRIVERS")}
  header={busy ? progress : undefined}
  {onDismiss}
  fullHeight
  loading={!list && !databases.failed(profile)}
>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  {#if !list}
    <EmptyState text={t(serverStatus.unavailable ? "SERVER_UNAVAILABLE" : "CONNECTION_ERROR")} class="h-full" />
  {:else}
    <div class={DIALOG_SECTIONS_CLASS}>
      {#if failed}
        <ErrorText text={failed} class="pb-2" />
      {/if}
      <SectionHeader label={t("DATABASE_DRIVERS_INSTALLED")} />
      {#each installed as driver (driver.key)}
        <ListRow
          title={driver.title}
          subtitle={joined(driver.engines, !!driver.engine.size && formatSize(driver.engine.size))}
          subtitleLines={2}
          leading={tile}
        >
          {#snippet trailing()}
            {#if driver.engine.packages.length}
              <TooltipIconButton label={t("UNINSTALL")} enabled={!busy} onclick={() => (removing = driver)}>
                <Trash />
              </TooltipIconButton>
            {/if}
          {/snippet}
        </ListRow>
      {/each}
      <SectionHeader label={t("DATABASE_DRIVERS_AVAILABLE")} divider />
      {#each offered as driver (driver.key)}
        <ListRow title={driver.title} subtitle={driver.engines} subtitleLines={2} leading={tile}>
          {#snippet trailing()}
            <TooltipIconButton
              label={t("INSTALL")}
              enabled={!busy}
              onclick={() => void act((key) => api.install(driver.engine.id, key))}
            >
              <Download />
            </TooltipIconButton>
          {/snippet}
        </ListRow>
      {:else}
        <EmptyState text={t("DATABASE_DRIVERS_AVAILABLE_NONE")} class="py-3" />
      {/each}
    </div>
  {/if}
</CompactDialog>

{#if removing}
  {const target = $derived(removing)}
  <ConfirmDialog
    title={t("UNINSTALL")}
    text={t("DATABASE_DRIVER_REMOVE_CONFIRM", target.title)}
    confirmLabel={t("UNINSTALL")}
    danger
    {gate}
    onConfirm={() => void uninstall(target)}
    onDismiss={() => (removing = null)}
  />
{/if}
