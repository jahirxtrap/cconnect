<script lang="ts">
  import Server from "@lucide/svelte/icons/server";
  import { untrack } from "svelte";
  import { joined } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import type { FileStore } from "$lib/screens/shared/fileStore.svelte";
  import SharedScreen from "$lib/screens/shared/SharedScreen.svelte";
  import { remoteUploads } from "$lib/services/remoteFilesApi";
  import { remoteFileUrl } from "$lib/services/remoteFileUrl";
  import type { HostBrowsing } from "./hostViews.svelte";

  interface Props {
    browsing: HostBrowsing;
    onBack: () => void;
  }

  const { browsing, onBack }: Props = $props();

  const opened = untrack(() => browsing);

  const store: FileStore = {
    id: `host|${opened.host.id}`,
    get title() {
      return joined(t("FILES"), opened.host.name);
    },
    watch: opened.watch,
    place: opened,
    api: opened.api,
    uploads: remoteUploads(opened.profile, opened.place),
    shared: false,
    rootIcon: Server,
    urlOf: (path) => remoteFileUrl(opened.profile, opened.place, path),
    toShared: opened.api.toShared,
    onBack: () => onBack(),
  };
</script>

<SharedScreen {store} />
