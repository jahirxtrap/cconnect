<script lang="ts">
  import SwitchTrack from "./SwitchTrack.svelte";

  interface Props {
    label: string;
    checked: boolean;
    onCheckedChange: (checked: boolean) => void;
    enabled?: boolean;
  }

  const { label, checked, onCheckedChange, enabled = true }: Props = $props();
</script>

<button
  type="button"
  role="switch"
  aria-label={label}
  aria-checked={checked}
  disabled={!enabled}
  onclick={() => onCheckedChange(!checked)}
  class="flex shrink-0 cursor-pointer rounded-full disabled:cursor-default disabled:opacity-40"
>
  <SwitchTrack {checked} />
</button>
