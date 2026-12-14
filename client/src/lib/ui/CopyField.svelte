<script lang="ts">
  import CopyButton from "./CopyButton.svelte";
  import InputField from "./InputField.svelte";

  interface Props {
    value: string;
    url?: boolean;
  }

  const { value, url = false }: Props = $props();
</script>

<InputField {value} oninput={() => {}} readonly singleLine {url}>
  {#snippet trailing()}
    <CopyButton copy={value} tooltip={false} />
  {/snippet}
</InputField>
