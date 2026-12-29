<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import PathField from "$lib/ui/PathField.svelte";

  interface Props {
    onConfirm: (path: string, name: string) => void;
    onDismiss: () => void;
  }

  const { onConfirm, onDismiss }: Props = $props();

  let path = $state("");
  let name = $state("");
</script>

<CompactDialog title={t("ADD_PROJECT")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm(path.trim(), name.trim())} enabled={!!path.trim()}>{t("CREATE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-2.5">
    <PathField value={path} onChange={(value) => (path = value)} label={t("MOVE_PROJECT_PATH")} autofocus />
    <InputField value={name} oninput={(value) => (name = value)} singleLine label={t("NAME")} />
  </div>
</CompactDialog>
