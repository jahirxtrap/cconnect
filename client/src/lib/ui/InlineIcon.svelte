<script lang="ts">
  import { ICON_GLUE, ICON_SPACE } from "$lib/platform/selection";
  import type { IconSource } from "./icons";
  import { ICON_MARK_CLASS, inlineIconClass } from "./inlineIcon";

  interface Props {
    icon: IconSource;
    leads?: boolean;
  }

  const { icon: Icon, leads = true }: Props = $props();
</script>

<span class={ICON_MARK_CLASS} aria-hidden="true"
  >{#if !leads}{ICON_GLUE}{/if}<span class={inlineIconClass(leads)}>{ICON_SPACE}<Icon /></span>{#if leads}{ICON_GLUE}{/if}</span
>
