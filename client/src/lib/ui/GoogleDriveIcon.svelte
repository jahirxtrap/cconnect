<script lang="ts">
  import { Icon, type LucideIconData, type LucideProps } from "@lucide/svelte";

  const props: LucideProps = $props();

  const GOOGLE_DRIVE: LucideIconData = {
    name: "google-drive",
    size: 24,
    node: [
      ["path", { d: "M12 9.25 5.4 20.25 2.1 14.75 8.7 3.75Z" }],
      ["path", { d: "M8.7 14.75h13.2l-3.3 5.5H5.4" }],
      ["path", { d: "M15.3 14.75 8.7 3.75h6.6l6.6 11Z" }],
    ],
  };
</script>

<Icon {...props} icon={GOOGLE_DRIVE} />
