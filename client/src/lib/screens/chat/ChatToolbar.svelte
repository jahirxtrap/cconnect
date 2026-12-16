<script lang="ts">
  import Gauge from "@lucide/svelte/icons/gauge";
  import ImageIcon from "@lucide/svelte/icons/image";
  import Layers from "@lucide/svelte/icons/layers";
  import Proportions from "@lucide/svelte/icons/proportions";
  import Radio from "@lucide/svelte/icons/radio";
  import Sparkles from "@lucide/svelte/icons/sparkles";
  import Workflow from "@lucide/svelte/icons/workflow";
  import { QUICK_CHAT_ICON } from "$lib/app/screens";
  import type { ImageChoice } from "$lib/data/chatModels";
  import { joined } from "$lib/data/format";
  import { choiceOf, modelOptions as imageModelOptions, sizeLabel, sizeOptions } from "$lib/data/imageModels";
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
    requestBytes: number | null;
    mediaBytes: number | null;
    limits: LimitWindow[];
    quickChatActive: boolean;
    image: ImageChoice | null;
    started: boolean;
    onImage: (choice: ImageChoice | null) => void;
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
    image,
    started,
    onImage,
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

  const imageModels = $derived(capabilities?.imageModels ?? []);
  const imageModel = $derived(imageModels.find((item) => item.id === image?.model) ?? null);
  const pickable = $derived(imageModels.length > 0 || (modelsAvailable && !(image && started)));
  const imageCounts = $derived(
    Array.from({ length: imageModel?.count ?? 0 }, (_, index) => ({ value: `${index + 1}`, label: `${index + 1}` })),
  );

  const pickImage = (id: string) => {
    const model = imageModels.find((item) => item.id === id);
    if (model) onImage(choiceOf(model, image));
  };

  const pickText = (id: string) => {
    onImage(null);
    onModel(id);
  };
</script>

{#snippet imageMenu()}
  <MenuOptions options={imageModelOptions(imageModels)} selected={image?.model ?? ""} onSelect={pickImage} />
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
{#if can.quickChat && !image}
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
    {:else if !pickable}
      <ToolbarState text={t("MODEL_UNAVAILABLE")} icon={image ? ImageIcon : Sparkles} />
    {:else}
      <ToolbarSelect
        label={t("MODEL")}
        icon={image ? ImageIcon : Sparkles}
        text={image ? (imageModel?.label ?? image.model) : modelLabel}
      >
        {#if image && started}
          {@render imageMenu()}
        {:else if imageModels.length && !started}
          <MenuSub text={t("MODEL_TEXT")} icon={Sparkles}>
            <MenuOptions options={modelOptions} selected={image ? "-" : modelSelected} onSelect={pickText} />
          </MenuSub>
          <MenuSub text={t("MODEL_IMAGE")} icon={ImageIcon}>
            {@render imageMenu()}
          </MenuSub>
          {#if !image && effortLevels.length}
            {@render effortItems()}
          {/if}
        {:else if effortLevels.length}
          <MenuSub text={modelLabel} icon={Sparkles}>
            <MenuOptions options={modelOptions} selected={modelSelected} onSelect={onModel} />
          </MenuSub>
          {@render effortItems()}
        {:else}
          <MenuOptions options={modelOptions} selected={modelSelected} onSelect={onModel} />
        {/if}
      </ToolbarSelect>
    {/if}

    {#if image && imageModel}
      {#if imageModel.sizes.length > 1}
        <ToolbarSelect label={t("IMAGE_SIZE")} icon={Proportions} text={sizeLabel(image.size)}>
          <MenuOptions options={sizeOptions(imageModel)} selected={image.size} onSelect={(size) => onImage({ ...image, size })} />
        </ToolbarSelect>
      {/if}
      {#if imageCounts.length > 1}
        <ToolbarSelect label={t("IMAGE_COUNT")} icon={Layers} text={`${image.count}`}>
          <MenuOptions options={imageCounts} selected={`${image.count}`} onSelect={(count) => onImage({ ...image, count: Number(count) })} />
        </ToolbarSelect>
      {/if}
    {/if}

    {#if !image}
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
    {/if}

    {#if (capabilities?.accounts ?? []).length > 1}
      <ToolbarSelect label={t("ACCOUNT")} icon={AccountIcon} text={accountLabel}>
        <MenuOptions options={accountOptions} selected={accountSelected} onSelect={onAccount} />
        {#if providerAccounts.length}
          <div class={MENU_DIVIDER_CLASS}></div>
          <MenuOptions options={providerAccounts} selected={accountSelected} onSelect={onAccount} />
        {/if}
      </ToolbarSelect>
    {/if}

    {#if !image}
      <ToolbarSelect
        label={t("STREAMING")}
        icon={Radio}
        iconClass={streamTokens ? "text-green" : "text-on-surface-variant"}
      >
        <MenuOptions options={streamingOptions} selected={streamingSelected} onSelect={onStreamTokens} />
      </ToolbarSelect>
    {/if}

    {#if can.visibility && !image}
      <VisibilityToggle {simpleMode} {onVisibility} />
    {/if}
  {/if}
  {#if !image}
    <SpeechToggle />
  {/if}
</div>

{#if !image && !disconnected && !connecting && !loading && ready && contextWindow !== null}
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
