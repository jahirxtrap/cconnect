<script lang="ts">
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { LINK_LOOKS } from "./linkStatus";
  import StatusDot from "./StatusDot.svelte";

  const look = $derived(serverStatus.link === "connected" ? null : LINK_LOOKS[serverStatus.link]);
</script>

<StatusDot class={look?.dot ?? "bg-green"} loading={look?.spinner ?? false} />
