<script lang="ts">
  import { isRawImage, needsRendering } from "$lib/data/mediaFormats";
  import { fileKindOf } from "$lib/data/previewKind";
  import { t } from "$lib/i18n/index.svelte";
  import { isServed, type FileFailure } from "$lib/services/mediaSource";
  import { mediaConverted } from "$lib/services/sharedApi";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import MissingFile from "$lib/ui/MissingFile.svelte";
  import OpenExternally from "./OpenExternally.svelte";

  interface Props {
    url: string;
    filename: string;
    failure?: FileFailure;
    detail?: string | null;
    class?: string;
  }

  const { url, filename, failure = "damaged", detail = null, class: className = "" }: Props = $props();

  const TEXTS: Record<FileFailure, string> = {
    damaged: "FILE_DAMAGED",
    unsupported: "FILE_UNSUPPORTED",
    large: "FILE_TOO_LARGE",
  };

  let there = $state<boolean | null>(null);

  const unrendered = $derived(
    fileKindOf(filename) === "image" && needsRendering(filename) && (isRawImage(filename) || !mediaConverted(url)),
  );
  const reason = $derived(failure === "damaged" && unrendered ? "unsupported" : failure);

  $effect(() => {
    let current = true;
    void isServed(url).then((found) => {
      if (current) there = found;
    });
    return () => {
      current = false;
    };
  });
</script>

{#if there === null}
  <div class={className}></div>
{:else if there}
  <EmptyState icon={fileIcon(filename)} text={t(TEXTS[reason])} {detail} class={className}>
    {#snippet action()}
      <OpenExternally {url} {filename} />
    {/snippet}
  </EmptyState>
{:else}
  <MissingFile {filename} {detail} class={className} />
{/if}
