<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const SD_CARD: LucideIconData = {
    name: "sd-card",
    size: 24,
    node: [
      ["path", { d: "M18 22H6a2 2 0 0 1-2-2V8.828a2 2 0 0 1 .586-1.414l4.828-4.828A2 2 0 0 1 10.828 2H18a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2Z" }],
      ["path", { d: "M10 7v3" }],
      ["path", { d: "M13 6v4" }],
      ["path", { d: "M16 6v4" }],
    ],
  };
</script>

<Icon {...props} icon={SD_CARD} />
