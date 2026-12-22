<script lang="ts">
  import { SECTION_DIVIDER_CLASS, SECTION_LABEL_CLASS } from "./sectionLabel";

  interface Props {
    label: string;
    divider?: boolean;
    menu?: boolean;
  }

  const { label, divider = false, menu = false }: Props = $props();
</script>

{#if divider}
  <div class={SECTION_DIVIDER_CLASS}></div>
{/if}
<p class="flex h-7 items-center {menu ? 'px-2.5' : 'px-1'} {SECTION_LABEL_CLASS}">
  {label}
</p>
