<script lang="ts">
  import { untrack } from "svelte";
  import { deviceFailureText, deviceLogText, type DeviceInfo } from "$lib/data/deviceModels";
  import { joined } from "$lib/data/format";
  import type { TerminalConnector } from "$lib/data/terminalLink";
  import PaneHeader from "$lib/screens/chat/PaneHeader.svelte";
  import { sessionLink } from "$lib/screens/terminal/sessionLink";
  import type TerminalSurface from "$lib/screens/terminal/TerminalSurface.svelte";
  import type { Profile } from "$lib/services/backend.svelte";
  import { createDevicesApi } from "$lib/services/devicesApi";
  import { SURFACE_FRAME_CLASS } from "$lib/ui/surfaceFrame";

  interface Props {
    device: DeviceInfo;
    profile: Profile;
    onBack: () => void;
  }

  const { device, profile, onBack }: Props = $props();

  const opened = untrack(() => ({ serial: device.serial, profile }));

  let pane = $state<ReturnType<typeof TerminalSurface> | null>(null);
  let Surface = $state<typeof TerminalSurface | null>(null);

  $effect(() => {
    if (Surface) return;
    void import("$lib/screens/terminal/TerminalSurface.svelte").then((module) => (Surface = module.default));
  });

  $effect(() => () => pane?.disconnect());

  const connect: TerminalConnector = (hooks, cols, rows) =>
    sessionLink(
      opened.profile,
      async (key) => {
        const session = await createDevicesApi(() => opened.profile).logcat(opened.serial, key);
        return session.ok ? session.value : { failure: deviceFailureText(session.failure) };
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
