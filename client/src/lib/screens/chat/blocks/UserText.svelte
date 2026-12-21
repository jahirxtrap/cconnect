<script lang="ts">
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import { runLines, type UserRun } from "$lib/data/userContent";
  import ExternalLinkDialog from "$lib/ui/ExternalLinkDialog.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import { chosen, OWN_LINKS } from "$lib/ui/linkOwner";
  import { menuPointOf, type SharedMenuHandler } from "$lib/ui/menuSurface";
  import { openWebLink } from "$lib/ui/webLink";

  interface Props {
    runs: UserRun[];
    onOpen?: ((url: string, name: string) => void) | null;
    onMenu?: SharedMenuHandler | null;
  }

  const { runs, onOpen = null, onMenu = null }: Props = $props();

  const lines = $derived(runLines(runs));

  let asked = $state<string | null>(null);

  const follow = (event: MouseEvent, url: string) => {
    event.preventDefault();
    openWebLink(url, chosen(event.currentTarget as Element), (link) => (asked = link));
  };

  const menu = (event: MouseEvent, url: string, name: string) => {
    if (!onMenu) return;
    event.preventDefault();
    onMenu(url, name, menuPointOf(event));
  };
</script>

<span {...OWN_LINKS} class="block"
  >{#each lines as line, row (row)}<span class="block"
      >{#each line as run, index (index)}{#if run.kind === "file"}{@const file = run.file}{@const Icon = fileIcon(file.name)}<button
            type="button"
            data-shared={file.url}
            onclick={() => onOpen?.(file.url, file.name)}
            oncontextmenu={(event) => menu(event, file.url, file.name)}
            class="inline-link"
            ><Icon class="md-link-icon" />{run.text}</button
          >{:else if run.kind === "link"}{@const url = run.url}<a href={url} onclick={(event) => follow(event, url)} class="inline-link"
            >{run.text}<ExternalLink class="md-link-icon" /></a
          >{:else}{run.text}{/if}{:else}<br />{/each}</span
    >{/each}{#if asked}<ExternalLinkDialog url={asked} onDismiss={() => (asked = null)} />{/if}</span
>
