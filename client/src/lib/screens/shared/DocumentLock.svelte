<script lang="ts">
  import { untrack } from "svelte";
  import { passwordPrompt } from "$lib/ui/passwordPrompt.svelte";
  import UnlockView from "./UnlockView.svelte";

  interface Props {
    filename: string;
    wrong: boolean;
    inline?: boolean;
    onPassword: (password: string) => void;
  }

  const { filename, wrong, inline = false, onPassword }: Props = $props();

  const leaving = new AbortController();

  const ask = async (again: boolean) => {
    const typed = await passwordPrompt.ask(filename, again, leaving.signal);
    if (typed !== null) onPassword(typed);
  };

  $effect(() => {
    untrack(() => {
      if (wrong || !inline) void ask(wrong);
    });
    return () => leaving.abort();
  });
</script>

<UnlockView onUnlock={() => void ask(false)} class="absolute inset-0" />
