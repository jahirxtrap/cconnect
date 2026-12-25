<script lang="ts">
  import Lock from "@lucide/svelte/icons/lock";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import InputField from "$lib/ui/InputField.svelte";

  interface Props {
    wrong: boolean;
    checking: boolean;
    onUnlock: (password: string) => void;
  }

  const { wrong, checking, onUnlock }: Props = $props();

  let typed = $state("");

  const ready = $derived(typed !== "" && !checking);

  const unlock = () => {
    if (ready) onUnlock(typed);
  };
</script>

<div class="absolute inset-0 flex flex-col items-center justify-center">
  <EmptyState icon={Lock} text={t("DOCUMENT_LOCKED")}>
    {#snippet action()}
      <InputField
        value={typed}
        oninput={(value) => (typed = value)}
        placeholder={t("PASSWORD")}
        error={wrong && !checking ? t("PASSWORD_WRONG") : null}
        onkeydown={(event) => {
          if (event.key === "Enter") unlock();
        }}
        singleLine
        secret
        autofocus
        class="w-64"
      />
      <Button enabled={ready} onclick={unlock}>{t("UNLOCK")}</Button>
    {/snippet}
  </EmptyState>
</div>
