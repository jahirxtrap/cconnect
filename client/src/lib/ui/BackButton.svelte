<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import { t } from "$lib/i18n/index.svelte";
  import TooltipIconButton from "./TooltipIconButton.svelte";

  interface Props {
    onclick: () => void;
  }

  const { onclick }: Props = $props();
</script>

<TooltipIconButton label={t("BACK")} {onclick}>
  <ArrowLeft />
</TooltipIconButton>
