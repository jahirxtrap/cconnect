<script lang="ts" module>
  import PanelLeftClose from "@lucide/svelte/icons/panel-left-close";
  import PanelLeftOpen from "@lucide/svelte/icons/panel-left-open";
  import PanelRightClose from "@lucide/svelte/icons/panel-right-close";
  import PanelRightOpen from "@lucide/svelte/icons/panel-right-open";

  const PANELS = {
    left: { opens: PanelLeftOpen, closes: PanelLeftClose, shortcut: "panel.left", width: "left_width" },
    right: { opens: PanelRightOpen, closes: PanelRightClose, shortcut: "panel.right", width: "right_width" },
  };
</script>

<script lang="ts">
  import RotateCcw from "@lucide/svelte/icons/rotate-ccw";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";

  interface Props {
    side: keyof typeof PANELS;
    open: boolean;
    onToggle: () => void;
  }

  const { side, open, onToggle }: Props = $props();

  const panel = $derived(PANELS[side]);
</script>

<MenuItem
  icon={open ? panel.closes : panel.opens}
  text={t(open ? "CLOSE" : "OPEN")}
  shortcut={panel.shortcut}
  onclick={onToggle}
/>
<MenuItem
  icon={RotateCcw}
  text={t("RESET_SIZE")}
  enabled={!settings.isDefault(panel.width)}
  onclick={() => settings.restore(panel.width)}
/>
