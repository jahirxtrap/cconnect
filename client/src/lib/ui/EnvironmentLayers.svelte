<script lang="ts" generics="T">
  import { untrack, type Snippet } from "svelte";
  import { backend, type Profile } from "$lib/services/backend.svelte";

  interface Props {
    openIn: (profile: Profile) => T | null;
    children: Snippet<[opened: T, profile: Profile]>;
  }

  const { openIn, children }: Props = $props();

  let visited = $state.raw<ReadonlySet<string>>(new Set());

  $effect.pre(() => {
    const id = backend.activeId;
    if (id) untrack(() => (visited = new Set([...visited, id])));
  });

  const layers = $derived(
    backend.environments.flatMap((profile) => {
      const opened = visited.has(profile.id) ? openIn(profile) : null;
      return opened === null ? [] : [{ profile, opened }];
    }),
  );
</script>

{#each layers as { profile, opened } (profile.id)}
  <div
    class="absolute inset-0 flex min-h-0 flex-col {profile.id === backend.activeId ? '' : 'pointer-events-none invisible'}"
  >
    {@render children(opened, profile)}
  </div>
{/each}
