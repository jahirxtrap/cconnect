<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const FOLDER_DATABASES: LucideIconData = {
    name: "folder-databases",
    size: 24,
    node: [
      ["path", { d: "M9 20H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H20a2 2 0 0 1 2 2v.2" }],
      ["ellipse", { cx: "17.5", cy: "13.5", rx: "4.5", ry: "1.5" }],
      ["path", { d: "M13 13.5v7a4.5 1.5 0 0 0 9 0v-7" }],
      ["path", { d: "M13 17a4.5 1.5 0 0 0 9 0" }],
    ],
  };
</script>

<Icon {...props} icon={FOLDER_DATABASES} />
