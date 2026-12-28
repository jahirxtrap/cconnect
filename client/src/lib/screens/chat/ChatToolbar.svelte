<script lang="ts">
  import AudioLines from "@lucide/svelte/icons/audio-lines";
  import Clapperboard from "@lucide/svelte/icons/clapperboard";
  import Gauge from "@lucide/svelte/icons/gauge";
  import ImageIcon from "@lucide/svelte/icons/image";
  import Layers from "@lucide/svelte/icons/layers";
  import Mic from "@lucide/svelte/icons/mic";
  import MonitorPlay from "@lucide/svelte/icons/monitor-play";
  import Proportions from "@lucide/svelte/icons/proportions";
  import Radio from "@lucide/svelte/icons/radio";
  import Sparkles from "@lucide/svelte/icons/sparkles";
  import Timer from "@lucide/svelte/icons/timer";
  import Workflow from "@lucide/svelte/icons/workflow";
  import { QUICK_CHAT_ICON } from "$lib/app/screens";
  import { MEDIA_KINDS, type MediaChoice, type MediaKind } from "$lib/data/chatModels";
  import { joined } from "$lib/data/format";
  import {
    choiceOf,
    KIND_LABELS,
    modelOptions as mediaModelOptions,
    OPTION_LABELS,
    shownOptions,
    valueLabel,
    valueOptions,
  } from "$lib/data/mediaModels";
  import type { PromptCache } from "$lib/data/promptCache";
  import type { LimitWindow } from "$lib/data/usageWindows";
  import { t } from "$lib/i18n/index.svelte";
  import {
    accountLabel,
    contextLimitFor,
    effortLevelsFor,
    optionLabel,
    signedOutAccount,
    ultracodeFor,
    type Capabilities,
  } from "$lib/services/capabilitiesApi";
  import { accountIcon } from "$lib/ui/accountIcon";
  import CompactSwitch from "$lib/ui/CompactSwitch.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import MenuOptions from "$lib/ui/MenuOptions.svelte";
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
    mediaBytes: number | null;
    limits: LimitWindow[];
    quickChatActive: boolean;
    media: MediaChoice | null;
    started: boolean;
    onMedia: (choice: MediaChoice | null) => void;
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
    mediaBytes,
    limits,
    quickChatActive,
    media,
    started,
    onMedia,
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
  const AccountIcon = $derived(accountIcon(providerAccounts.some((item) => item.value === account)));
  const signedOut = $derived(signedOutAccount(capabilities, account) !== null);

  const modelsAvailable = $derived((capabilities?.models.length ?? 0) > 0);
  const modelLabel = $derived(optionLabel(capabilities?.models, model));
  const contextWindow = $derived(contextLimitFor(capabilities, model, autoCompact, compactWindow));
  const permissionLabel = $derived(optionLabel(capabilities?.permissionModes, permissionMode));
  const permission = $derived(permissionStyle(permissionMode));
  const serverPermission = $derived(capabilities?.defaults.permissionMode ?? "");

  const KIND_ICONS: Record<MediaKind, typeof Sparkles> = { image: ImageIcon, video: Clapperboard, audio: AudioLines };
  const OPTION_ICONS: Record<string, typeof Sparkles> = {
    size: Proportions,
    aspect_ratio: Proportions,
    count: Layers,
    resolution: MonitorPlay,
    duration: Timer,
    voice: Mic,
  };

  const mediaModels = $derived(capabilities?.mediaModels ?? null);
  const offeredKinds = $derived(MEDIA_KINDS.filter((kind) => (mediaModels?.[kind].length ?? 0) > 0));
  const mediaModel = $derived(media ? (mediaModels?.[media.kind].find((item) => item.id === media.model) ?? null) : null);
  const pickable = $derived(offeredKinds.length > 0 || (modelsAvailable && !(media && started)));

  const pickMedia = (kind: MediaKind, id: string) => {
    const model = mediaModels?.[kind].find((item) => item.id === id);
    if (model) onMedia(choiceOf(kind, model, media?.kind === kind ? media : null));
  };

  const pickText = (id: string) => {
    onMedia(null);
    onModel(id);
  };
</script>

{#snippet mediaMenu(kind: MediaKind)}
  <MenuOptions
    options={mediaModelOptions(mediaModels?.[kind] ?? [])}
    selected={media?.kind === kind ? media.model : ""}
    onSelect={(id) => pickMedia(kind, id)}
  />
{/snippet}

{#snippet effortItems()}
  <div class={MENU_DIVIDER_CLASS}></div>
  <MenuSlider icon={Gauge} options={effortOptions} selected={effortSelected} onPick={onEffort} />
  {#if ultracodeOffered}
    <MenuItem text={t("ULTRACODE")} icon={Workflow} closeOnSelect={false} onclick={() => onUltracode(!ultracode)}>
      {#snippet trailing()}
        <CompactSwitch checked={ultracode} onCheckedChange={onUltracode} />
      {/snippet}
    </MenuItem>
  {/if}
{/snippet}

<div class="flex h-full min-w-0 flex-1 items-stretch {TOOLBAR_GAP_CLASS}">
{#if can.quickChat && !media}
  <ToolbarToggle label={t("QUICK_CHAT")} pressed={quickChatActive} onclick={onQuickChat}>
    <QUICK_CHAT_ICON size={CHIP_ICON_SIZE} class="text-accent" />
  </ToolbarToggle>
{/if}

<div
  {@attach hscrollbar({ wheel: true })}
  class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 items-center {TOOLBAR_GAP_CLASS}"
>
  {#if disconnected}
    <ToolbarState text={t(LINK_LOOKS.disconnected.text)} dot={LINK_LOOKS.disconnected.dot} />
  {:else if connecting || !ready}
    <ToolbarState text={connecting ? t(LINK_LOOKS.connecting.text) : t("LOADING")} loading />
  {:else}
    {#if switching}
      <ToolbarState text={t("LOADING")} loading />
    {:else if !pickable}
      <ToolbarState text={t("MODEL_UNAVAILABLE")} icon={media ? KIND_ICONS[media.kind] : Sparkles} />
    {:else}
      <ToolbarSelect
        label={t("MODEL")}
        icon={media ? KIND_ICONS[media.kind] : Sparkles}
        text={media ? (mediaModel?.label ?? media.model) : modelLabel}
      >
        {#if media && started}
          {@render mediaMenu(media.kind)}
        {:else if offeredKinds.length && !started}
          <MenuSub text={t("MODEL_TEXT")} icon={Sparkles}>
            <MenuOptions options={modelOptions} selected={media ? "-" : modelSelected} onSelect={pickText} />
          </MenuSub>
          {#each offeredKinds as kind (kind)}
            <MenuSub text={t(KIND_LABELS[kind])} icon={KIND_ICONS[kind]}>
              {@render mediaMenu(kind)}
            </MenuSub>
          {/each}
          {#if !media && effortLevels.length}
            {@render effortItems()}
          {/if}
        {:else if effortLevels.length}
          <MenuSub text={modelLabel} heading={t("MODEL")} icon={Sparkles}>
            <MenuOptions options={modelOptions} selected={modelSelected} onSelect={onModel} />
          </MenuSub>
          {@render effortItems()}
        {:else}
          <MenuOptions options={modelOptions} selected={modelSelected} onSelect={onModel} />
        {/if}
      </ToolbarSelect>
    {/if}

    {#if media && mediaModel}
      {#each shownOptions(mediaModel) as option (option.name)}
        {const chosen = $derived(media.options[option.name] ?? "")}
        <ToolbarSelect label={t(OPTION_LABELS[option.name])} icon={OPTION_ICONS[option.name]} text={valueLabel(option.name, chosen)}>
          <MenuOptions
            options={valueOptions(option)}
            selected={chosen}
            onSelect={(value) => onMedia({ ...media, options: { ...media.options, [option.name]: value } })}
          />
        </ToolbarSelect>
      {/each}
    {/if}

    {#if !media}
      <ToolbarSelect label={t("PERMISSIONS")} icon={permission.icon} iconClass={permission.tone} text={permissionLabel}>
        {#each permissionOptions as option (option.value)}
          {const style = $derived(permissionStyle(option.value || serverPermission))}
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
    {/if}

    {#if signedOut || (capabilities?.accounts ?? []).length > 1}
      <ToolbarSelect
        label={t(signedOut ? "ACCOUNT_PENDING" : "ACCOUNT")}
        icon={AccountIcon}
        iconClass={signedOut ? "text-orange" : undefined}
        text={accountLabel(capabilities, account)}
      >
        <MenuOptions options={accountOptions} selected={accountSelected} onSelect={onAccount} />
        {#if providerAccounts.length}
          <div class={MENU_DIVIDER_CLASS}></div>
          <MenuOptions options={providerAccounts} selected={accountSelected} onSelect={onAccount} />
        {/if}
      </ToolbarSelect>
    {/if}

    {#if !media}
      <ToolbarSelect
        label={t("STREAMING")}
        icon={Radio}
        iconClass={streamTokens ? "text-green" : "text-on-surface-variant"}
      >
        <MenuOptions options={streamingOptions} selected={streamingSelected} onSelect={onStreamTokens} />
      </ToolbarSelect>
    {/if}

    {#if can.visibility && !media}
      <VisibilityToggle {simpleMode} {onVisibility} />
    {/if}
  {/if}
  {#if !media}
    <SpeechToggle />
  {/if}
</div>

{#if !media && !disconnected && !connecting && !loading && ready && contextWindow !== null}
  <ContextRing
    tokens={contextTokens ?? 0}
    limit={contextWindow}
    {cache}
    bytes={mediaBytes}
    byteLimit={capabilities?.mediaLimit ?? null}
    {limits}
  />
{/if}
</div>
