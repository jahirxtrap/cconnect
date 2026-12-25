<script lang="ts">
  import { Icon, type LucideProps } from "@lucide/svelte";
  import { fileIconData } from "./fileIconData";

  const props: LucideProps = $props();

  const FILE_POWERPOINT = fileIconData("file-powerpoint", "M10 18v-6h2.25a1.9 1.9 0 0 1 0 3.8H10");
</script>

<Icon {...props} icon={FILE_POWERPOINT} />
