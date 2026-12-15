<script lang="ts">
  import type { AuthInput } from "$lib/data/auth";
  import { environmentQrText } from "$lib/data/qrPayload";
  import { t } from "$lib/i18n/index.svelte";
  import QrDialog from "$lib/ui/QrDialog.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    title: string;
    url: string;
    name: string;
    auth: AuthInput;
    securityKey: string;
    onDismiss: () => void;
  }

  const { title, url, name, auth, securityKey, onDismiss }: Props = $props();

  let withKey = $state(false);

  const text = $derived(environmentQrText(url, name, auth, withKey ? securityKey : ""));
</script>

<QrDialog {title} choices={[{ label: t("ENVIRONMENT"), text, hint: t("QR_ENVIRONMENT_HINT") }]} {onDismiss}>
  {#if securityKey}
    <SwitchRow title={t("INCLUDE_SECURITY_KEY")} checked={withKey} onChange={(value) => (withKey = value)} />
  {/if}
</QrDialog>
