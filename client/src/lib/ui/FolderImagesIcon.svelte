<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const FOLDER_IMAGES: LucideIconData = {
    name: "folder-images",
    size: 24,
    node: [
      ["path", { d: "M8 20H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v1.2" }],
      ["rect", { width: "10", height: "9", x: "12", y: "13", rx: "1.5" }],
      ["path", { d: "M15 16h.01" }],
      ["path", { d: "m14 22 4.1-4.1a1.5 1.5 0 0 1 2.1 0L22 19.7" }],
    ],
  };
</script>

<Icon {...props} icon={FOLDER_IMAGES} />
