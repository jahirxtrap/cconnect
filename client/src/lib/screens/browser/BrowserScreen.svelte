<script lang="ts">
  import { navigation } from "$lib/app/navigation.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import BrowserView from "./BrowserView.svelte";
</script>

<div class="flex h-full flex-col">
  <AppTopBar title={t("BROWSER")} onBack={() => navigation.back()} />

  <BrowserView />
</div>
