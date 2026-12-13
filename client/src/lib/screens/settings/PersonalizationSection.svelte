<script lang="ts">
  import ImageIcon from "@lucide/svelte/icons/image";
  import Languages from "@lucide/svelte/icons/languages";
  import Moon from "@lucide/svelte/icons/moon";
  import Package from "@lucide/svelte/icons/package";
  import Palette from "@lucide/svelte/icons/palette";
  import Sun from "@lucide/svelte/icons/sun";
  import SunMoon from "@lucide/svelte/icons/sun-moon";
  import SwatchBook from "@lucide/svelte/icons/swatch-book";
  import Type from "@lucide/svelte/icons/type";
  import { chatBackground } from "$lib/data/chatBackground.svelte";
  import { NO_BACKGROUND } from "$lib/design/backgrounds";
  import { theme, type ThemeMode } from "$lib/design/theme.svelte";
  import { i18n, t, type Locale } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import ChatBackdrop from "$lib/screens/chat/ChatBackdrop.svelte";
  import PacksDialog from "$lib/screens/packs/PacksDialog.svelte";
  import { useServerPacks } from "$lib/services/serverPacks.svelte";
  import PreferenceRow from "$lib/ui/PreferenceRow.svelte";
  import PreferenceSelect from "$lib/ui/PreferenceSelect.svelte";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";
  import SelectDialog from "$lib/ui/SelectDialog.svelte";
  import SettingsGroup from "$lib/ui/SettingsGroup.svelte";
  import AccentDialog from "./AccentDialog.svelte";
  import AccentPicker from "./AccentPicker.svelte";
  import ChatBackgroundDialog from "./ChatBackgroundDialog.svelte";
  import FontDialog from "./FontDialog.svelte";
  import { rowHint, type SettingsDialog } from "./settingsIndex";
  import { appearanceOptions, appearanceTabs, localeOptions, themeTabLabel } from "./settingsValues";
  import ThemeDialog from "./ThemeDialog.svelte";
  import ThemePicker from "./ThemePicker.svelte";
  import { useSettingsDialog } from "./useSettingsDialog.svelte";

  const MOBILE_ROWS: readonly SettingsDialog[] = ["appearance", "theme", "language", "accent"];

  let dialog = $state<SettingsDialog | null>(null);
  let themeTabIndex = $state(0);

  const themeTabs = $derived(appearanceTabs());
  const appearances = $derived(appearanceOptions());
  const locales = $derived(localeOptions());
  const appearanceIcon = $derived(theme.mode === "light" ? Sun : theme.mode === "dark" ? Moon : SunMoon);

  const highlight = useSettingsDialog("personalization", (opened) => (dialog = opened), MOBILE_ROWS);
  useServerPacks();
</script>

<SettingsGroup label={t("SETTINGS_PERSONALIZATION")}>
  {#if layout.mobile}
    <PreferenceRow
      icon={appearanceIcon}
      title={t("APPEARANCE")}
      summary={rowHint("appearance")}
      onclick={() => (dialog = "appearance")}
    />
    <PreferenceRow icon={SwatchBook} title={t("THEME")} summary={rowHint("theme")} onclick={() => (dialog = "theme")} />
    <PreferenceRow icon={Palette} title={t("ACCENT")} summary={rowHint("accent")} onclick={() => (dialog = "accent")}>
      {#snippet trailing()}
        <span class="flex h-7 w-9 items-center justify-center"><span class="size-5 rounded-full" style="background: {theme.appAccent}"></span></span>
      {/snippet}
    </PreferenceRow>
  {:else}
    <PreferenceRow icon={appearanceIcon} title={t("APPEARANCE")} flash={highlight.is("appearance")}>
      {#snippet trailing()}
        <SegmentedButtons
          options={appearances.map((option) => option.label)}
          selected={appearances.findIndex((option) => option.value === theme.mode)}
          onSelect={(index) => theme.setMode(appearances[index].value as ThemeMode)}
          shortcuts={false}
        />
      {/snippet}
    </PreferenceRow>
    <PreferenceRow icon={SwatchBook} title={t("THEME")} flash={highlight.is("theme")}>
      {#snippet trailing()}
        <SegmentedButtons
          options={themeTabs.map(themeTabLabel)}
          selected={themeTabIndex}
          onSelect={(index) => (themeTabIndex = index)}
          shortcuts={false}
        />
      {/snippet}
      <ThemePicker tab={themeTabs[themeTabIndex]} />
    </PreferenceRow>
    <PreferenceRow icon={Palette} title={t("ACCENT")} flash={highlight.is("accent")}>
      <AccentPicker />
    </PreferenceRow>
  {/if}
  <PreferenceRow
    icon={ImageIcon}
    title={t("CHAT_BACKGROUND")}
    summary={rowHint("chat_background")}
    flash={highlight.is("chat_background")}
    onclick={() => (dialog = "chat_background")}
  >
    {#snippet trailing()}
      {#if chatBackground.current !== NO_BACKGROUND}
        <span class="flex h-7 w-9 items-center justify-center">
          <span class="relative size-6 overflow-hidden rounded-md border border-outline-variant bg-background">
            <ChatBackdrop thumbnail id={chatBackground.current} effects={chatBackground.effects} />
          </span>
        </span>
      {/if}
    {/snippet}
  </PreferenceRow>
  <PreferenceRow icon={Type} title={t("FONT")} summary={rowHint("font")} onclick={() => (dialog = "font")}>
    {#snippet trailing()}
      <span class="flex h-7 w-9 items-center justify-center text-title-lg">😃</span>
    {/snippet}
  </PreferenceRow>
  <PreferenceRow icon={Package} title={t("PACKS")} summary={rowHint("packs")} onclick={() => (dialog = "packs")} />
  {#if layout.mobile}
    <PreferenceRow
      icon={Languages}
      title={t("LANGUAGE")}
      summary={rowHint("language")}
      onclick={() => (dialog = "language")}
    />
  {:else}
    <PreferenceSelect
      icon={Languages}
      title={t("LANGUAGE")}
      options={locales}
      selected={i18n.locale}
      onSelect={(value) => i18n.set(value as Locale)}
      flash={highlight.is("language")}
    />
  {/if}
</SettingsGroup>

{#if dialog === "appearance"}
  <SelectDialog
    title={t("APPEARANCE")}
    options={appearances}
    selected={theme.mode}
    onSelect={(value) => theme.setMode(value as ThemeMode)}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "theme"}
  <ThemeDialog tabs={themeTabs} onDismiss={() => (dialog = null)} />
{:else if dialog === "language"}
  <SelectDialog
    title={t("LANGUAGE")}
    options={locales}
    selected={i18n.locale}
    onSelect={(value) => i18n.set(value as Locale)}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "accent"}
  <AccentDialog
    title={t("ACCENT")}
    selected={theme.accentId}
    closeOnPick
    onSelect={(choice) => {
      if (choice !== null) theme.setAccent(choice);
    }}
    onDismiss={() => (dialog = null)}
  />
{:else if dialog === "font"}
  <FontDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "packs"}
  <PacksDialog onDismiss={() => (dialog = null)} />
{:else if dialog === "chat_background"}
  <ChatBackgroundDialog onDismiss={() => (dialog = null)} />
{/if}
