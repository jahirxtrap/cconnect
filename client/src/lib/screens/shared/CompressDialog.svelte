<script lang="ts">
  import { untrack } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { sharedApi } from "$lib/services/sharedApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    defaultName: string;
    onConfirm: (name: string, format: string, password: string) => void;
    onDismiss: () => void;
  }

  const { defaultName, onConfirm, onDismiss }: Props = $props();

  const ZIP = "zip";
  const PLAIN_SIGNS = /^[ -~]*$/;

  let name = $state(untrack(() => defaultName));
  let format = $state(ZIP);
  let formats = $state([ZIP]);
  let lockable = $state<string[]>([]);
  let typed = $state("");

  const locks = $derived(lockable.includes(format));
  const password = $derived(locks ? typed : "");
  const refused = $derived(format === ZIP && !PLAIN_SIGNS.test(password));

  $effect(() => {
    void sharedApi.compressFormats().then((result) => {
      if (!result) return;
      if (result.all.length) formats = result.all;
      lockable = result.locked;
    });
  });
</script>

<CompactDialog title={t("COMPRESS")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm(name.trim(), format, password)} enabled={!!name.trim() && !refused}>
      {t("COMPRESS")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-3">
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} singleLine />
    <SelectField
      label={t("FORMAT")}
      selected={format}
      options={formats.map((value) => ({ value, label: value.toUpperCase() }))}
      onSelect={(value) => (format = value)}
    />
    {#if locks}
      <InputField
        value={typed}
        oninput={(value) => (typed = value)}
        label={t("PASSWORD")}
        error={refused ? t("ZIP_PASSWORD_SIGNS") : null}
        singleLine
        secret
        optional
      />
    {/if}
  </div>
</CompactDialog>
