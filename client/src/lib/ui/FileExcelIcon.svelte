<script lang="ts">
  import { Icon, type LucideProps } from "@lucide/svelte";
  import { fileIconData } from "./fileIconData";

  const props: LucideProps = $props();

  const FILE_EXCEL = fileIconData("file-excel", "m9 12 6 6", "m15 12-6 6");
</script>

<Icon {...props} icon={FILE_EXCEL} />
