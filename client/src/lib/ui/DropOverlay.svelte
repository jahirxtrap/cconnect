<script lang="ts">
  import { DROP_BORDER_CLASS } from "./fileDrop";

  interface Props {
    framed?: boolean;
  }

  const { framed = false }: Props = $props();
</script>

<div
  class="drop-overlay pointer-events-none absolute z-35 {framed
    ? 'inset-0 rounded-panel'
    : 'inset-x-(--page-inset) top-0 bottom-(--page-inset) rounded-lg'} {DROP_BORDER_CLASS} bg-accent/12"
></div>
