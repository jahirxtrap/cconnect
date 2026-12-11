<script lang="ts">
  import type { ConnectedClient } from "$lib/data/connectedClients";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InfoSections from "$lib/ui/InfoSections.svelte";
  import { clientSections, clientTitle } from "./clientDetails";

  interface Props {
    client: ConnectedClient;
    projectName: (key: string) => string;
    onDismiss: () => void;
  }

  const { client, projectName, onDismiss }: Props = $props();
</script>

<CompactDialog title={clientTitle(client)} subtitle={t("INFORMATION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CLOSE")}</Button>
  {/snippet}
  <InfoSections sections={clientSections(client, projectName)} />
</CompactDialog>
