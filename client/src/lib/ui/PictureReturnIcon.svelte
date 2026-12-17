<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const PICTURE_RETURN: LucideIconData = {
    name: "picture-return",
    size: 24,
    node: [
      ["path", { d: "M8 4H2v6" }],
      ["path", { d: "m2 4 6 6" }],
      ["path", { d: "M21 10V7a2 2 0 0 0-2-2h-7" }],
      ["path", { d: "M3 14v2a2 2 0 0 0 2 2h3" }],
      ["rect", { x: "12", y: "14", width: "10", height: "7", rx: "1" }],
    ],
  };
</script>

<Icon {...props} icon={PICTURE_RETURN} />
