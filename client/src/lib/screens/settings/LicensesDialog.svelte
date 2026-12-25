<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import { joined } from "$lib/data/format";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { openExternal } from "$lib/platform";
  import { appLicenses, serverLicenses, type LicensedPackage, type Licenses } from "$lib/services/licensesApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_SECTIONS_CLASS } from "$lib/ui/CompactDialog.svelte";
  import EmptyState, { NO_RESULTS_ICON } from "$lib/ui/EmptyState.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import SearchBar from "$lib/ui/SearchBar.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();

  let app = $state.raw<Licenses | null | undefined>(undefined);
  let server = $state.raw<Licenses | null | undefined>(undefined);
  let query = $state("");
  let opened = $state.raw<{ item: LicensedPackage; from: Licenses } | null>(null);

  const matching = (from: Licenses | null | undefined) => {
    const words = query.trim().toLowerCase();
    const packages = from?.packages ?? [];
    return words ? packages.filter(({ name, license }) => `${name} ${license}`.toLowerCase().includes(words)) : packages;
  };

  const sections = $derived(
    [
      { label: t("LICENSES_APP"), from: app, packages: matching(app) },
      { label: t("SERVER"), from: server, packages: matching(server) },
    ].filter(({ packages }) => packages.length),
  );

  $effect(() => {
    void appLicenses().then((found) => (app = found));
    if (serverStatus.unavailable) server = null;
    else void serverLicenses().then((found) => (server = found));
  });
</script>

{#snippet back()}
  <TooltipIconButton label={t("BACK")} onclick={() => (opened = null)}>
    <ArrowLeft />
  </TooltipIconButton>
{/snippet}

{#snippet search()}
  <SearchBar value={query} oninput={(value) => (query = value)} placeholder={t("SEARCH")} />
{/snippet}

<CompactDialog
  title={opened?.item.name ?? t("LICENSES")}
  subtitle={opened && joined(opened.item.version, opened.item.license)}
  titleLeading={opened ? back : undefined}
  header={opened ? undefined : search}
  onDismiss={() => (opened ? (opened = null) : onDismiss())}
  loading={app === undefined || server === undefined}
  fullHeight
>
  {#snippet buttons()}
    {#if opened?.item.url}
      <Button onclick={() => opened && openExternal(opened.item.url)} variant="outlined">{t("REPOSITORY")}</Button>
    {/if}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  {#if opened}
    {#each opened.item.texts as id (id)}
      <p class="selectable pb-4 text-body-sm wrap-anywhere whitespace-pre-wrap text-on-surface-variant">{opened.from.texts[id]}</p>
    {:else}
      <EmptyState text={t("LICENSE_NO_TEXT")} class="h-full" />
    {/each}
  {:else}
    <div class={DIALOG_SECTIONS_CLASS}>
      {#each sections as { label, from, packages }, index (label)}
        <SectionHeader {label} divider={index > 0} />
        {#each packages as item (`${item.name}@${item.version}`)}
          <ListRow
            title={item.name}
            subtitle={joined(item.version, item.license)}
            onclick={() => from && (opened = { item, from })}
          />
        {/each}
      {:else}
        <EmptyState icon={NO_RESULTS_ICON} text={t("NO_RESULTS")} class="flex-1" />
      {/each}
    </div>
  {/if}
</CompactDialog>
