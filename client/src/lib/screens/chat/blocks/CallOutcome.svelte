<script lang="ts">
  import type { Snippet } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import CodeBlock from "$lib/ui/CodeBlock.svelte";
  import PlainText from "$lib/ui/PlainText.svelte";

  interface Props {
    result: string | null;
    blockedBy?: string | null;
    resultView?: Snippet<[string]>;
  }

  const { result, blockedBy = null, resultView }: Props = $props();
</script>

{#if blockedBy}
  <div class="chat-gap mt-1.5 flex flex-col">
    <PlainText text={t("HOOK_BLOCKED", blockedBy)} class="font-bold text-on-surface-variant" />
    {#if result?.trim()}
      <PlainText text={result.trim()} class="text-on-surface-variant" />
    {/if}
  </div>
{:else if result?.trim()}
  <div class="mt-1.5">
    {#if resultView}
      {@render resultView(result)}
    {:else}
      <CodeBlock code={result} lang={t("RESULT")} />
    {/if}
  </div>
{/if}
