<script lang="ts">
  import type { LucideProps } from "@lucide/svelte";
  import Apple from "~icons/logos/apple";

  const { size = 24, class: className = "" }: LucideProps = $props();
</script>

<Apple width={size} height={size} fill="currentColor" class="shrink-0 {className}" aria-hidden="true" />
