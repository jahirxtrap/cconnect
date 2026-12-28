<script lang="ts">
  import { untrack } from "svelte";
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import CircleUser from "@lucide/svelte/icons/circle-user";
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Server from "@lucide/svelte/icons/server";
  import Settings from "@lucide/svelte/icons/settings";
  import { navigation } from "$lib/app/navigation.svelte";
  import ScreenStack from "$lib/app/ScreenStack.svelte";
  import { useHighlight } from "$lib/app/useHighlight.svelte";
  import { isTouch, openExternal } from "$lib/platform";
  import { useRefreshTick } from "$lib/platform/useRefreshTick.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { backend, environmentOptions } from "$lib/services/backend.svelte";
  import { accountsStore } from "$lib/data/accountsStore.svelte";
  import { claudeRefresh } from "$lib/data/claudeRefresh.svelte";
  import { claudeStatus } from "$lib/data/claudeStatus.svelte";
  import { settingsApi } from "$lib/services/settingsApi";
  import { tabs } from "$lib/screens/chat/tabs.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import ChoiceMenu from "$lib/ui/ChoiceMenu.svelte";
  import type { IconSource } from "$lib/ui/icons";
  import PullToRefresh from "$lib/ui/PullToRefresh.svelte";
  import { cssLength, PAGE_INSET, rem } from "$lib/ui/rem";
  import SearchBar, { HEADER_SEARCH_CLASS } from "$lib/ui/SearchBar.svelte";
  import { scrollbarWidth } from "$lib/ui/scrollbar";
  import { SECTION_LABEL_CLASS } from "$lib/ui/sectionLabel";
  import SideNav from "$lib/ui/SideNav.svelte";
  import SideNavItem from "$lib/ui/SideNavItem.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import ClaudeDetail, {
    CLAUDE_GROUPS,
    CLAUDE_ICONS,
    CLAUDE_KINDS,
    CLAUDE_MEMORY,
    CLAUDE_TITLES,
    STATUS_PAGE,
    type ClaudeKind,
  } from "./ClaudeDetail.svelte";
  import ClaudeActions from "./ClaudeActions.svelte";
  import ClaudeSections from "./ClaudeSections.svelte";

  claudeStatus.forget();

  const GENERAL = "general";

  let query = $state("");
  let width = $state(0);
  let deficit = $state(0);
  let searchNeeded = $state(0);
  let pushed = $state(false);

  const highlight = useHighlight();
  const chat = $derived(tabs.state);
  const detail = $derived(
    (CLAUDE_KINDS as readonly string[]).includes(navigation.sub ?? "") ? (navigation.sub as ClaudeKind) : null,
  );
  const tabbed = $derived(navigation.centered);
  const searchFits = $derived(!searchNeeded || width >= searchNeeded);
  const searchable = $derived(detail !== null && detail !== "status");
  const loggedAccounts = $derived(accountsStore.items.filter((account) => account.loggedIn));
  const tick = $derived(claudeRefresh.tick + (chat.connected ? 1 : 0));
  const refreshing = $derived(claudeRefresh.refreshing);
  const SECTION_REM = 24;
  const MAX_COLUMNS = 4;
  const sectionGap = cssLength(PAGE_INSET);
  let sectionsWidth = $state(0);
  let sectionsScroller = $state<HTMLDivElement | null>(null);
  const columnsWidth = $derived(sectionsWidth + (sectionsScroller ? scrollbarWidth(sectionsScroller) : 0));
  const columns = $derived(
    tabbed
      ? Math.max(1, Math.min(MAX_COLUMNS, Math.floor((columnsWidth + sectionGap) / (SECTION_REM * rem() + sectionGap))))
      : 1,
  );

  const refresh = () => claudeRefresh.run();

  const leave = () => {
    if (pushed) navigation.closeSub();
    else navigation.clearSub();
  };

  const select = (id: ClaudeKind | typeof GENERAL) => {
    query = "";
    if (id === GENERAL) leave();
    else navigation.showSub(id);
  };

  const open = (kind: ClaudeKind) => {
    if (tabbed) {
      navigation.showSub(kind);
      return;
    }
    navigation.openSub(kind);
    pushed = true;
  };

  useRefreshTick(() => void refresh());

  $effect(() => {
    if (navigation.sub === null) pushed = false;
  });

  $effect(() => {
    if (!tabbed) deficit = 0;
  });

  $effect(() => {
    if (!searchFits) query = "";
  });

  $effect(() => {
    const missing = deficit;
    if (missing <= 0) return;
    untrack(() => {
      if (tabbed && searchFits) searchNeeded = width + missing;
    });
  });

  $effect(() => {
    void tick;
    void backend.activeId;
    void accountsStore.load();
  });
</script>

{#snippet sharedActions()}
  {#if loggedAccounts.length > 1}
    <ChoiceMenu
      label={t("ACCOUNT")}
      icon={CircleUser}
      options={loggedAccounts.map((account) => ({ value: account.id, label: account.label }))}
      selected={accountsStore.defaultId}
      onSelect={(id) => void settingsApi.update({ account: id }).then(() => void refresh())}
    />
  {/if}
  <ChoiceMenu
    label={t("ENVIRONMENT")}
    icon={Server}
    enabled={!settings.environmentLocked}
    options={environmentOptions()}
    selected={chat.environmentId ?? ""}
    onSelect={(id) => chat.selectEnvironment(id)}
  />
  {#if !isTouch}
    <ClaudeActions />
  {/if}
{/snippet}

{#snippet navItem(id: ClaudeKind | typeof GENERAL, label: string, icon: IconSource)}
  <SideNavItem {label} {icon} current={(detail ?? GENERAL) === id} onclick={() => select(id)} />
{/snippet}

{#snippet sections()}
  <PullToRefresh
    bind:scroller={sectionsScroller}
    {refreshing}
    onRefresh={() => void refresh()}
    memory={CLAUDE_MEMORY}
  >
    <div class="px-(--page-inset) pb-(--page-inset)">
      <div bind:clientWidth={sectionsWidth}>
        <ClaudeSections
          {tick}
          {columns}
          flashCli={highlight.is("cli")}
          onOpen={open}
          onAccountsChanged={() => void refresh()}
        />
      </div>
    </div>
  </PullToRefresh>
{/snippet}

<div bind:clientWidth={width} class="flex h-full flex-col">
  {#if tabbed}
    <AppTopBar title={t("CLAUDE")} server bind:deficit>
      {#snippet navigationIcon()}
        <TooltipIconButton label={t("BACK")} onclick={() => navigation.back()}>
          <ArrowLeft />
        </TooltipIconButton>
      {/snippet}
      {#snippet search()}
        {#if searchFits}
          <div class="flex {HEADER_SEARCH_CLASS} min-w-40 shrink {searchable ? '' : 'invisible'}">
            <SearchBar value={query} oninput={(value) => (query = value)} placeholder={t("SEARCH")} class="flex-1" />
          </div>
        {/if}
      {/snippet}
      {#snippet actions()}
        {#if detail === "status"}
          <TooltipIconButton label={t("STATUS_OPEN_PAGE")} onclick={() => openExternal(STATUS_PAGE)}>
            <ExternalLink />
          </TooltipIconButton>
        {/if}
        {@render sharedActions()}
      {/snippet}
    </AppTopBar>
    <div class="flex min-h-0 flex-1 pl-(--page-inset)">
      <SideNav>
        {@render navItem(GENERAL, t("SETTINGS_GENERAL"), Settings)}
        {#each CLAUDE_GROUPS as group (group.label)}
          <p class="flex h-8 shrink-0 items-end px-2.5 pb-1 {SECTION_LABEL_CLASS}">{t(group.label)}</p>
          {#each group.kinds as kind (kind)}
            {@render navItem(kind, t(CLAUDE_TITLES[kind]), CLAUDE_ICONS[kind])}
          {/each}
        {/each}
        <div class="h-2 shrink-0"></div>
        {@render navItem("status", t(CLAUDE_TITLES.status), CLAUDE_ICONS.status)}
      </SideNav>
      <div class="flex min-w-0 flex-1 flex-col">
        {#if detail}
          {#key `${backend.activeId}|${detail}`}
            <ClaudeDetail kind={detail} embedded {query} onClose={leave} />
          {/key}
        {:else}
          {@render sections()}
        {/if}
      </div>
    </div>
  {:else}
    <ScreenStack open={detail !== null}>
      <AppTopBar title={t("CLAUDE")} server>
        {#snippet navigationIcon()}
          <TooltipIconButton label={t("BACK")} onclick={() => navigation.back()}>
            <ArrowLeft />
          </TooltipIconButton>
        {/snippet}
        {#snippet actions()}
          {@render sharedActions()}
        {/snippet}
      </AppTopBar>
      {@render sections()}

      {#snippet over()}
        {#if detail}
          {#key backend.activeId}
            <ClaudeDetail kind={detail} onClose={leave} />
          {/key}
        {/if}
      {/snippet}
    </ScreenStack>
  {/if}
</div>
