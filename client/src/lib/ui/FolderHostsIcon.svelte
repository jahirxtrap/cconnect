<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const FOLDER_HOSTS: LucideIconData = {
    name: "folder-hosts",
    size: 24,
    node: [
      ["path", { d: "M9 20H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v1" }],
      ["rect", { width: "9", height: "4", x: "13", y: "12", rx: "1" }],
      ["rect", { width: "9", height: "4", x: "13", y: "18", rx: "1" }],
      ["path", { d: "M16 14h.01" }],
      ["path", { d: "M16 20h.01" }],
    ],
  };
</script>

<Icon {...props} icon={FOLDER_HOSTS} />
