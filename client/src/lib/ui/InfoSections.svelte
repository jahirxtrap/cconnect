<script lang="ts">
  import InfoRow from "./InfoRow.svelte";
  import type { InfoSection } from "./infoSections";
  import SettingsGroup from "./SettingsGroup.svelte";

  interface Props {
    sections: InfoSection[];
  }

  const { sections }: Props = $props();
</script>

<div class="flex flex-col gap-1 pb-1">
  {#each sections as group (group.title)}
    <SettingsGroup label={group.title}>
      {#each group.lines as entry (entry.label)}
        <InfoRow label={entry.label} value={entry.value} class="selectable px-3" />
      {/each}
    </SettingsGroup>
  {/each}
</div>
