<script lang="ts">
  import { Icon, type LucideProps } from "@lucide/svelte";
  import { fileIconData } from "./fileIconData";

  const props: LucideProps = $props();

  const FILE_PDF = fileIconData(
    "file-pdf",
    "M8 18c2.2-1 4-4 4-6.3 0-.9-.4-1.2-.8-1.2s-.8.4-.7 1.2c.3 2.3 2.6 4.5 4.7 4.6.9 0 1-.9.2-1.1-1.9-.5-5.2.3-7.4 2.8",
  );
</script>

<Icon {...props} icon={FILE_PDF} />
