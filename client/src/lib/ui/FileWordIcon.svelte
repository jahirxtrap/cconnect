<script lang="ts">
  import { Icon, type LucideProps } from "@lucide/svelte";
  import { fileIconData } from "./fileIconData";

  const props: LucideProps = $props();

  const FILE_WORD = fileIconData("file-word", "m8 12 1.5 6 2.5-5 2.5 5 1.5-6");
</script>

<Icon {...props} icon={FILE_WORD} />
