<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const FOLDER_DEVICES: LucideIconData = {
    name: "folder-devices",
    size: 24,
    node: [
      ["path", { d: "M10 20H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v.6" }],
      ["rect", { width: "7", height: "10", x: "14", y: "12", rx: "1.5" }],
      ["path", { d: "M17.5 19h.01" }],
    ],
  };
</script>

<Icon {...props} icon={FOLDER_DEVICES} />
