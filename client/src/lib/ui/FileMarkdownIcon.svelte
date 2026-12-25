<script lang="ts">
  import { Icon, type LucideProps } from "@lucide/svelte";
  import { fileIconData } from "./fileIconData";

  const props: LucideProps = $props();

  const FILE_MARKDOWN = fileIconData("file-markdown", "M8.5 18v-6l3.5 4 3.5-4v6");
</script>

<Icon {...props} icon={FILE_MARKDOWN} />
