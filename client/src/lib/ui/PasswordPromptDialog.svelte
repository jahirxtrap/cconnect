<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import Button from "./Button.svelte";
  import CompactDialog from "./CompactDialog.svelte";
  import InputField from "./InputField.svelte";
  import { passwordPrompt } from "./passwordPrompt.svelte";

  let typed = $state("");

  const question = $derived(passwordPrompt.question);

  $effect(() => {
    void question;
    typed = "";
  });
</script>

{#if question}
  {const { name, wrong, answer } = $derived(question)}
  <CompactDialog title={t("DOCUMENT_LOCKED")} description={name} onDismiss={() => answer(null)}>
    {#snippet buttons()}
      <Button variant="outlined" onclick={() => answer(null)}>{t("CANCEL")}</Button>
      <Button enabled={typed !== ""} onclick={() => answer(typed)}>{t("UNLOCK")}</Button>
    {/snippet}
    <InputField
      value={typed}
      oninput={(value) => (typed = value)}
      label={t("PASSWORD")}
      error={wrong ? t("PASSWORD_WRONG") : null}
      onkeydown={(event) => {
        if (event.key === "Enter" && typed) answer(typed);
      }}
      singleLine
      secret
      autofocus
    />
  </CompactDialog>
{/if}
