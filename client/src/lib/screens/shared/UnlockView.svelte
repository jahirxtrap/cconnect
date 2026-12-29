<script lang="ts">
  import Lock from "@lucide/svelte/icons/lock";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";

  interface Props {
    onUnlock: () => void;
    class?: string;
  }

  const { onUnlock, class: className = "" }: Props = $props();
</script>

<EmptyState icon={Lock} text={t("DOCUMENT_LOCKED")} class={className}>
  {#snippet action()}
    <Button onclick={onUnlock}>{t("UNLOCK")}</Button>
  {/snippet}
</EmptyState>
