<script lang="ts">
  import type { LucideProps } from "@lucide/svelte";
  import Android from "~icons/logos/android-icon";

  const { size = 24, class: className = "" }: LucideProps = $props();
</script>

<Android width={size} height={size} class="shrink-0 {className}" aria-hidden="true" />
