<script lang="ts">
  import Folder from "@lucide/svelte/icons/folder";
  import type { Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import InputField from "./InputField.svelte";
  import PathPickerDialog from "./PathPickerDialog.svelte";
  import { pickPath } from "./pathPicker.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    value: string;
    onChange: (value: string) => void;
    onPick?: (path: string) => void;
    onUpload?: ((file: File) => void) | null;
    label: string;
    mode?: "dir" | "file";
    onThisMachine?: boolean;
    browsable?: boolean;
    placeholder?: string;
    optional?: boolean;
    enabled?: boolean;
    autofocus?: boolean;
    trailing?: Snippet;
  }

  const {
    value,
    onChange,
    onPick,
    onUpload = null,
    label,
    mode = "dir",
    onThisMachine = false,
    browsable = true,
    placeholder,
    optional = false,
    enabled = true,
    autofocus = false,
    trailing: extra,
  }: Props = $props();

  let browsing = $state(false);

  const take = (path: string) => {
    browsing = false;
    (onPick ?? onChange)(path);
  };

  const browse = async () => {
    const picked = onThisMachine ? await pickPath(mode) : "fallback";
    if (picked === "fallback") browsing = true;
    else if (picked) take(picked);
  };
</script>

<InputField {value} oninput={onChange} {label} {placeholder} {optional} {enabled} {autofocus} singleLine url>
  {#snippet trailing()}
    {#if browsable}
      <TooltipIconButton label={t("CHOOSE")} {enabled} onclick={() => void browse()}>
        <Folder />
      </TooltipIconButton>
    {/if}
    {@render extra?.()}
  {/snippet}
</InputField>

{#if browsing}
  <PathPickerDialog
    {mode}
    start={value}
    onUpload={onUpload &&
      ((file) => {
        browsing = false;
        onUpload(file);
      })}
    onConfirm={take}
    onDismiss={() => (browsing = false)}
  />
{/if}
