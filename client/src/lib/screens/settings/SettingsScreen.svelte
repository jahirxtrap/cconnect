<script lang="ts">
  import Screen from "$lib/app/Screen.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import RefreshButton from "$lib/ui/RefreshButton.svelte";
  import SearchBar from "$lib/ui/SearchBar.svelte";
  import type { SettingsSection } from "./sections";
  import SettingsSections from "./SettingsSections.svelte";
  import { useSettingsPage } from "./settingsPage.svelte";

  let blocks = $state<Partial<Record<SettingsSection, HTMLElement | null>>>({});

  const page = useSettingsPage((section) => blocks[section]?.scrollIntoView({ block: "start", behavior: "instant" }));
</script>

<Screen
  title={t("SETTINGS")}
  refresh={page.refresh}
  memory="settings"
>
  {#snippet actions()}
    <RefreshButton refresh={page.refresh} />
  {/snippet}
  {#snippet toolbar()}
    <div class="px-4 py-2">
      <SearchBar value={page.query} oninput={page.search} placeholder={t("SETTINGS_SEARCH")} />
    </div>
  {/snippet}
  <div class="flex w-full flex-col px-4 pb-4">
    <SettingsSections {page} bind:blocks />
  </div>
</Screen>
