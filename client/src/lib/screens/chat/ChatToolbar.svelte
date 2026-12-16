<script lang="ts">
  import Gauge from "@lucide/svelte/icons/gauge";
  import Radio from "@lucide/svelte/icons/radio";
  import Sparkles from "@lucide/svelte/icons/sparkles";
  import Workflow from "@lucide/svelte/icons/workflow";
  import { QUICK_CHAT_ICON } from "$lib/app/screens";
  import { joined } from "$lib/data/format";
  import type { PromptCache } from "$lib/data/promptCache";
  import type { LimitWindow } from "$lib/data/usageWindows";
  import { t } from "$lib/i18n/index.svelte";
  import {
    contextLimitFor,
    effortLevelsFor,
    optionLabel,
    ultracodeFor,
    type Capabilities,
  } from "$lib/services/capabilitiesApi";
  import { accountIcon } from "$lib/ui/accountIcon";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuSlider from "$lib/ui/MenuSlider.svelte";
  import MenuSub from "$lib/ui/MenuSub.svelte";
  import { MENU_DIVIDER_CLASS, MENU_ICON_SIZE } from "$lib/ui/menuSurface";
  import { LINK_LOOKS } from "$lib/ui/linkStatus";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import ContextRing from "./ContextRing.svelte";
  import { permissionStyle } from "./permissionStyle";
  import { CHIP_ICON_SIZE, TOOLBAR_GAP_CLASS } from "./toolbarChips";
  import ToolbarSelect from "./ToolbarSelect.svelte";
  import ToolbarState from "./ToolbarState.svelte";
  import ToolbarToggle from "./ToolbarToggle.svelte";
  import SpeechToggle from "./SpeechToggle.svelte";
  import VisibilityToggle from "./VisibilityToggle.svelte";
  import { can } from "$lib/platform/appWindow";

  interface Props {
    capabilities: Capabilities | null;
    ready: boolean;
    connecting: boolean;
    switching: boolean;
    disconnected: boolean;
    loading: boolean;
    model: string;
    modelSelected: string;
    effortSelected: string;
    ultracode: boolean;
    permissionMode: string;
    permissionSelected: string;
    account: string;
    accountSelected: string;
    onAccount: (value: string) => void;
    streamTokens: boolean;
    streamingSelected: string;
    simpleMode: boolean;
    contextTokens: number | null;
    cache: PromptCache | null;
    autoCompact: boolean;
    compactWindow: number | null;
    requestBytes: number | null;
    mediaBytes: number | null;
    limits: LimitWindow[];
    quickChatActive: boolean;
    onModel: (value: string) => void;
    onEffort: (value: string) => void;
    onUltracode: (on: boolean) => void;
    onPermissionMode: (value: string) => void;
    onStreamTokens: (value: string) => void;
    onVisibility: () => void;
    onQuickChat: () => void;
  }

  const {
    capabilities,
    ready,
    connecting,
    switching,
    disconnected,
    loading,
    model,
    modelSelected,
    effortSelected,
    ultracode,
    permissionMode,
    permissionSelected,
    account,
    accountSelected,
    onAccount,
    streamTokens,
    streamingSelected,
    simpleMode,
    contextTokens,
    cache,
    autoCompact,
    compactWindow,
    requestBytes,
    mediaBytes,
    limits,
    quickChatActive,
    onModel,
    onEffort,
    onUltracode,
    onPermissionMode,
    onStreamTokens,
    onVisibility,
    onQuickChat,
  }: Props = $props();

  const serverOption = { value: "", label: t("SERVER_DEFAULT") };

  const modelOptions = $derived([
    serverOption,
    ...(capabilities?.models ?? []).map((item) => ({ value: item.id, label: item.label })),
  ]);
  const effortLevels = $derived(effortLevelsFor(capabilities, model));
  const ultracodeOffered = $derived(ultracodeFor(capabilities, model));
  const effortOptions = $derived([
    { value: "", label: joined(t("SERVER_DEFAULT"), capabilities?.defaults.effort) },
    ...effortLevels.map((value) => ({ value, label: value })),
  ]);
  const permissionOptions = $derived([
    serverOption,
    ...(capabilities?.permissionModes ?? []).map((item) => ({ value: item.id, label: item.label })),
  ]);
  const streamingOptions = $derived([
    { value: "", label: t("SERVER_DEFAULT") },
    { value: "on", label: t("OPTION_ON") },
    { value: "off", label: t("OPTION_OFF") },
  ]);
  const accountOptions = $derived([
    serverOption,
    ...(capabilities?.accounts ?? [])
      .filter((item) => !item.provider)
      .map((item) => ({ value: item.id, label: item.label })),
  ]);
  const providerAccounts = $derived(
    (capabilities?.accounts ?? [])
      .filter((item) => item.provider)
      .map((item) => ({ value: item.id, label: item.label })),
  );
  const activeAccount = $derived(capabilities?.accounts?.find((item) => item.id === account));
  const accountLabel = $derived(activeAccount?.label ?? account);
  const AccountIcon = $derived(accountIcon(!!activeAccount?.provider));

  const modelsAvailable = $derived((capabilities?.models.length ?? 0) > 0);
  const modelLabel = $derived(optionLabel(capabilities?.models, model));
  const contextWindow = $derived(contextLimitFor(capabilities, model, autoCompact, compactWindow));
  const permissionLabel = $derived(optionLabel(capabilities?.permissionModes, permissionMode));
  const permission = $derived(permissionStyle(permissionMode));
  const serverPermission = $derived(capabilities?.defaults.permissionMode ?? "");
</script>

{#snippet choices(options: { value: string; label: string }[], selected: string, onPick: (value: string) => void)}
  {#each options as option (option.value)}
    <MenuItem text={option.label} selected={option.value === selected} onclick={() => onPick(option.value)} />
  {/each}
{/snippet}

<div class="flex h-full min-w-0 flex-1 items-stretch {TOOLBAR_GAP_CLASS}">
{#if can.quickChat}
  <ToolbarToggle label={t("QUICK_CHAT")} pressed={quickChatActive} onclick={onQuickChat}>
    <QUICK_CHAT_ICON size={CHIP_ICON_SIZE} class="text-accent" />
  </ToolbarToggle>
{/if}

<div
  use:hscrollbar={{ wheel: true }}
  class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 items-center {TOOLBAR_GAP_CLASS}"
>
  {#if disconnected}
    <ToolbarState text={t(LINK_LOOKS.disconnected.text)} dot={LINK_LOOKS.disconnected.dot} />
  {:else if connecting || !ready}
    <ToolbarState text={connecting ? t(LINK_LOOKS.connecting.text) : t("LOADING")} loading />
  {:else}
    {#if switching}
      <ToolbarState text={t("LOADING")} loading />
    {:else if !modelsAvailable}
      <ToolbarState text={t("MODEL_UNAVAILABLE")} icon={Sparkles} />
    {:else}
      <ToolbarSelect label={t("MODEL")} icon={Sparkles} text={modelLabel}>
        {#if effortLevels.length}
          <MenuSub text={modelLabel} icon={Sparkles}>
            {@render choices(modelOptions, modelSelected, onModel)}
          </MenuSub>
          <div class={MENU_DIVIDER_CLASS}></div>
          <MenuSlider icon={Gauge} options={effortOptions} selected={effortSelected} onPick={onEffort} />
          {#if ultracodeOffered}
            <MenuItem text={t("ULTRACODE")} icon={Workflow} closeOnSelect={false} onclick={() => onUltracode(!ultracode)}>
              {#snippet trailing()}
                <CompactSwitch checked={ultracode} onCheckedChange={onUltracode} />
              {/snippet}
            </MenuItem>
          {/if}
        {:else}
          {@render choices(modelOptions, modelSelected, onModel)}
        {/if}
      </ToolbarSelect>
    {/if}

    <ToolbarSelect label={t("PERMISSIONS")} icon={permission.icon} iconClass={permission.tone} text={permissionLabel}>
      {#each permissionOptions as option (option.value)}
        {@const style = permissionStyle(option.value || serverPermission)}
        <MenuItem
          text={option.label}
          selected={option.value === permissionSelected}
          onclick={() => onPermissionMode(option.value)}
        >
          {#snippet leading()}
            <style.icon size={MENU_ICON_SIZE} class="shrink-0 {style.tone}" />
          {/snippet}
        </MenuItem>
      {/each}
    </ToolbarSelect>

    {#if (capabilities?.accounts ?? []).length > 1}
      <ToolbarSelect label={t("ACCOUNT")} icon={AccountIcon} text={accountLabel}>
        {@render choices(accountOptions, accountSelected, onAccount)}
        {#if providerAccounts.length}
          <div class={MENU_DIVIDER_CLASS}></div>
          {@render choices(providerAccounts, accountSelected, onAccount)}
        {/if}
      </ToolbarSelect>
    {/if}

    <ToolbarSelect
      label={t("STREAMING")}
      icon={Radio}
      iconClass={streamTokens ? "text-green" : "text-on-surface-variant"}
    >
      {@render choices(streamingOptions, streamingSelected, onStreamTokens)}
    </ToolbarSelect>

    {#if can.visibility}
      <VisibilityToggle {simpleMode} {onVisibility} />
    {/if}
  {/if}
  <SpeechToggle />
</div>

{#if !disconnected && !connecting && !loading && ready && contextWindow !== null}
  <ContextRing
    tokens={contextTokens ?? 0}
    limit={contextWindow}
    {cache}
    bytes={mediaBytes}
    totalBytes={requestBytes}
    byteLimit={capabilities?.requestLimit ?? null}
    {limits}
  />
{/if}
</div>
