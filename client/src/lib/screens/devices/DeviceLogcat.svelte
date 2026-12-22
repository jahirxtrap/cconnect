<script lang="ts">
  import { untrack } from "svelte";
  import { deviceFailureText, deviceLogText, type DeviceInfo } from "$lib/data/deviceModels";
  import { joined } from "$lib/data/format";
  import type { TerminalConnector } from "$lib/data/terminalLink";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import { sessionLink } from "$lib/screens/terminal/sessionLink";
  import type TerminalSurface from "$lib/screens/terminal/TerminalSurface.svelte";
  import { createDevicesApi } from "$lib/services/devicesApi";
  import { SURFACE_FRAME_CLASS } from "$lib/ui/surfaceFrame";

  interface Props {
    device: DeviceInfo;
    onBack: () => void;
  }

  const { device, onBack }: Props = $props();

  const { serial } = untrack(() => device);

  let pane = $state<ReturnType<typeof TerminalSurface> | null>(null);
  let Surface = $state<typeof TerminalSurface | null>(null);

  $effect(() => {
    if (Surface) return;
    void import("$lib/screens/terminal/TerminalSurface.svelte").then((module) => (Surface = module.default));
  });

  $effect(() => () => pane?.disconnect());

  const connect: TerminalConnector = (hooks, cols, rows) =>
    sessionLink(
      async (profile, key) => {
        const opened = await createDevicesApi(() => profile).logcat(serial, key);
        return opened.ok ? opened.value : { failure: deviceFailureText(opened.failure) };
      },
      hooks,
      cols,
      rows,
    );
</script>

<PaneHeader title={joined(deviceLogText(device.platform), device.name)} {onBack} />
<div class="{SURFACE_FRAME_CLASS} min-h-0 flex-1 bg-terminal">
  {#if Surface}
    <Surface bind:this={pane} {connect} autofocus={false} />
  {/if}
</div>
