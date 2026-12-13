<script lang="ts">
  import Keyboard from "@lucide/svelte/icons/keyboard";
  import { untrack } from "svelte";
  import type { ServerSshHost } from "$lib/data/connectionModels";
  import type { TerminalConnector } from "$lib/data/terminalLink";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch } from "$lib/platform";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import { serverSshLink } from "$lib/screens/terminal/serverSshLink";
  import { TERMINAL_KEYS } from "$lib/screens/terminal/terminalKeys";
  import type TerminalSurface from "$lib/screens/terminal/TerminalSurface.svelte";
  import SoftKeys from "$lib/ui/SoftKeys.svelte";
  import { SURFACE_FRAME_CLASS, SURFACE_KEYS_CLASS } from "$lib/ui/surfaceFrame";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    host: ServerSshHost;
    onBack: () => void;
  }

  const { host, onBack }: Props = $props();

  const opened = untrack(() => host);
  const connect: TerminalConnector = (hooks, cols, rows) => serverSshLink(opened, hooks, cols, rows);

  let pane = $state<ReturnType<typeof TerminalSurface> | null>(null);
  let Surface = $state<typeof TerminalSurface | null>(null);

  $effect(() => {
    if (Surface) return;
    void import("$lib/screens/terminal/TerminalSurface.svelte").then((module) => (Surface = module.default));
  });

  $effect(() => () => pane?.disconnect());
</script>

<PaneHeader title={host.name} {onBack} />
<div class="flex min-h-0 flex-1 flex-col">
  <div class="{SURFACE_FRAME_CLASS} min-h-0 flex-1 bg-terminal">
    {#if Surface}
      <Surface bind:this={pane} {connect} />
    {/if}
  </div>
  {#if isTouch}
    <div class={SURFACE_KEYS_CLASS}>
      <SoftKeys keys={TERMINAL_KEYS} onKey={(bytes) => pane?.sendKey(bytes)} />
      <TooltipIconButton label={t("KEYBOARD")} tooltip={false} class="size-8" onclick={() => pane?.toggleKeyboard()}>
        <Keyboard />
      </TooltipIconButton>
    </div>
  {/if}
</div>
