<script lang="ts">
  import Check from "@lucide/svelte/icons/check";
  import Copy from "@lucide/svelte/icons/copy";
  import { t } from "$lib/i18n/index.svelte";
  import CachedIcon from "./CachedIcon.svelte";
  import { CopyFeedback } from "./copyFeedback.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    copy: string | (() => unknown);
    label?: string;
    tooltip?: boolean;
    class?: string;
  }

  const { copy, label = t("COPY"), tooltip = true, class: className = "" }: Props = $props();

  const feedback = new CopyFeedback();

  const run = () => {
    if (typeof copy === "string") feedback.copy(copy);
    else {
      copy();
      feedback.mark();
    }
  };
</script>

<TooltipIconButton {label} {tooltip} active={feedback.copied} onclick={run} class={className}>
  <CachedIcon icon={feedback.copied ? Check : Copy} />
</TooltipIconButton>
