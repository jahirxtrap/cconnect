<script lang="ts">
  import Download from "@lucide/svelte/icons/download";
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Info from "@lucide/svelte/icons/info";
  import Lightbulb from "@lucide/svelte/icons/lightbulb";
  import MessageSquareWarning from "@lucide/svelte/icons/message-square-warning";
  import OctagonAlert from "@lucide/svelte/icons/octagon-alert";
  import TriangleAlert from "@lucide/svelte/icons/triangle-alert";
  import { FILE_ICONS } from "./fileIcons";

  const ICON_SIZE = 16;
</script>

<div data-marks>
  <ExternalLink size={ICON_SIZE} />
  <Download size={ICON_SIZE} />
  <Info size={ICON_SIZE} />
  <Lightbulb size={ICON_SIZE} />
  <MessageSquareWarning size={ICON_SIZE} />
  <TriangleAlert size={ICON_SIZE} />
  <OctagonAlert size={ICON_SIZE} />
</div>
<div data-files>
  {#each FILE_ICONS as Icon, index (index)}
    <Icon size={ICON_SIZE} />
  {/each}
</div>
