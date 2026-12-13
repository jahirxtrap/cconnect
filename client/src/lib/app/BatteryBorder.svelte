<script lang="ts">
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import type { BatteryLevel } from "$lib/services/systemApi";

  const TONES: Record<BatteryLevel, string> = { low: "text-orange", critical: "text-red" };

  const list = $derived(chatListFor(backend.active));
  const level = $derived(settings.batteryBorder ? (list?.power?.level ?? null) : null);
</script>

{#if level}
  <div
    aria-hidden="true"
    class="pointer-events-none fixed inset-0 z-90 opacity-50 shadow-[inset_0_0_0_2px_currentColor] {TONES[level]}"
  ></div>
{/if}
