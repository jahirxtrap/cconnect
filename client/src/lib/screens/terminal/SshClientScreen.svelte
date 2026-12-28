<script lang="ts">
  import { navigation } from "$lib/app/navigation.svelte";
  import ScreenStack from "$lib/app/ScreenStack.svelte";
  import { type SshProfile } from "$lib/data/sshStore.svelte";
  import { isTauri } from "$lib/platform";
  import { sshLink } from "./sshLink";
  import SshHostsList from "./SshHostsList.svelte";
  import TerminalSession from "./TerminalSession.svelte";

  let active = $state<SshProfile | null>(null);

  const open = (profile: SshProfile) => {
    active = profile;
  };

  navigation.intercept(() => (active !== null ? () => (active = null) : null), { screen: true });
</script>

<ScreenStack open={active !== null}>
  <SshHostsList onSelect={open} onBack={() => navigation.back()} />

  {#snippet over()}
    {#if active}
      {const profile = $derived(active)}
      <TerminalSession
        title={profile.name || profile.host}
        connect={(hooks, cols, rows) => sshLink(profile, hooks, cols, rows)}
        unavailable={!isTauri}
        onClose={() => (active = null)}
      />
    {/if}
  {/snippet}
</ScreenStack>
