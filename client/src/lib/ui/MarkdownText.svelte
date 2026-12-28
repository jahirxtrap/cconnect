<script lang="ts">
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import { openLinkedFile } from "$lib/app/filePreview";
  import type { GalleryFile } from "$lib/data/chatModels";
  import { linkedFileName } from "$lib/data/format";
  import { isInstallLink } from "$lib/data/installRequest";
  import { theme } from "$lib/design/theme.svelte";
  import type { SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { noteAnchor } from "$lib/markdown/footnotes";
  import { anchorName, createSegmenter, type MarkdownFlavor, type Segment } from "$lib/markdown/render";
  import { backend, sharedRootOf } from "$lib/services/backend.svelte";
  import { besideFile } from "$lib/services/fileLinks";
  import { contextFileLinks, contextServer } from "$lib/services/serverContext";
  import CconnectBlockView from "./CconnectBlockView.svelte";
  import CodeBlock from "./CodeBlock.svelte";
  import DiagramBlock from "./DiagramBlock.svelte";
  import ExternalLinkDialog from "./ExternalLinkDialog.svelte";
  import FormulaBlock from "./FormulaBlock.svelte";
  import FrontMatter from "./FrontMatter.svelte";
  import { gridHeight } from "./gridHeight";
  import InlineIcon from "./InlineIcon.svelte";
  import { chosen, linkOwner, OWN_LINKS } from "./linkOwner";
  import { decorated, type LinkIcon } from "./markdownDecorations";
  import { linkIconTemplate, markTemplates } from "./markdownIcons";
  import MarkdownImage from "./MarkdownImage.svelte";
  import { MEDIA_ROW_CLASS } from "./mediaFrame";
  import { holderUrl, menuPointOf, sharedHolderOf, type SharedMenuHandler } from "./menuSurface";
  import { EXTERNAL_LINK, openWebLink, WEB_LINK } from "./webLink";

  interface Props {
    text: string;
    onSharedLink?: ((url: string, filename: string, gallery?: GalleryFile[]) => void) | null;
    onSharedMenu?: SharedMenuHandler | null;
    onSuggest?: SuggestionPicker | null;
    linkTarget?: ((href: string) => (() => void) | null) | null;
    flavor?: MarkdownFlavor;
    fileUrl?: string | null;
    dense?: boolean;
    class?: string;
  }

  const {
    text,
    onSharedLink = null,
    onSharedMenu = null,
    onSuggest = null,
    linkTarget = null,
    flavor = "chat",
    fileUrl = null,
    dense = false,
    class: className = "",
  }: Props = $props();

  const DIAGRAM_LANG = "mermaid";
  const ANCHOR = "#";

  const segments = $derived(createSegmenter(flavor));
  const server = contextServer();
  const projectFile = contextFileLinks();
  const sharedRoot = $derived(sharedRootOf(server()));
  const resolved = $derived(backend.resolveShared(text, server()));
  const parts = $derived(segments(resolved));
  const shared = (url: string) => url.startsWith(sharedRoot);
  const fileAt = (href: string) => (fileUrl ? besideFile(fileUrl, href) : projectFile(href));

  let root = $state<HTMLElement | null>(null);
  let externalLink = $state<string | null>(null);

  const decode = (name: string) => {
    try {
      return decodeURIComponent(name);
    } catch {
      return name;
    }
  };

  const goTo = (name: string) => {
    const wanted = decode(name);
    const places = [...(root?.querySelectorAll<HTMLElement>("[data-anchor]") ?? [])];
    const place = places.find((node) => node.dataset.anchor === wanted) ?? places.find((node) => node.dataset.anchor === anchorName(wanted));
    if (!place) return;
    for (let folded = place.closest("details"); folded; folded = folded.parentElement?.closest("details") ?? null) folded.open = true;
    place.scrollIntoView({ block: "start" });
  };

  const open = (url: string, filename = linkedFileName(url), gallery?: GalleryFile[], picked = false) => {
    const target = linkTarget?.(url);
    if (target) return target();
    if (url.startsWith(ANCHOR)) return goTo(url.slice(ANCHOR.length));
    if (onSharedLink && shared(url)) return onSharedLink(url, filename, gallery?.filter((file) => shared(file.url)));
    const file = fileAt(url);
    if (file) return openLinkedFile(file);
    if (isInstallLink(url) || EXTERNAL_LINK.test(url)) openWebLink(url, picked, (link) => (externalLink = link));
  };

  const linkIcon = (url: string): LinkIcon | null => {
    if (!url || url.startsWith(ANCHOR)) return null;
    if (isInstallLink(url)) return { icon: markTemplates().install, leads: true };
    const file = linkTarget?.(url) || shared(url) ? url : fileAt(url);
    if (file) return { icon: linkIconTemplate(file), leads: true };
    return WEB_LINK.test(url) ? { icon: markTemplates().external, leads: false } : null;
  };

  const imageUrl = (source: string) => (EXTERNAL_LINK.test(source) || source.startsWith("data:") ? source : fileAt(source));

  const onClick = (event: MouseEvent) => {
    const anchor = (event.target as HTMLElement).closest("a");
    const url = anchor && linkOwner(anchor) === event.currentTarget ? anchor.getAttribute("href") : null;
    if (!url) return;
    event.preventDefault();
    open(url, linkedFileName(url), undefined, chosen(anchor));
  };

  const onContextMenu = (event: MouseEvent) => {
    if (!onSharedMenu) return;
    const holder = sharedHolderOf(event.target);
    const url = holder && holderUrl(holder);
    if (!url || !shared(url)) return;
    event.preventDefault();
    onSharedMenu(url, linkedFileName(url), menuPointOf(event));
  };
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  {...OWN_LINKS}
  bind:this={root}
  class="markdown chat-gap flex w-full flex-col {dense ? 'markdown-dense' : ''} {flavor === 'chat' ? '' : 'markdown-document'} {className}"
  onclickcapture={onClick}
  oncontextmenu={onContextMenu}
  {@attach decorated(() => ({ dark: theme.dark, linkIcon, imageUrl }))}
>
  {@render blocks(parts)}
</div>

{#snippet blocks(list: Segment[])}
  {#each list as part, index (index)}
    {#if part.kind === "code"}
      {#if part.lang === DIAGRAM_LANG && part.closed}
        <DiagramBlock source={part.code} lang={part.lang} />
      {:else}
        <CodeBlock code={part.code} lang={part.lang} />
      {/if}
    {:else if part.kind === "math"}
      <FormulaBlock source={part.source} />
    {:else if part.kind === "images"}
      <div {@attach gridHeight} class={MEDIA_ROW_CLASS}>
        {#each part.items as image, at (at)}
          <MarkdownImage url={image.url} alt={image.alt} onOpen={open} />
        {/each}
      </div>
    {:else if part.kind === "block"}
      <CconnectBlockView data={part.data} onOpen={open} onMenu={onSharedMenu} {onSuggest} />
    {:else if part.kind === "details"}
      <details class="w-full" open={part.open}>
        <summary class="cursor-pointer select-none"><InlineIcon icon={ChevronRight} />{@html part.summary}</summary>
        <div class="chat-gap flex flex-col pt-1 pl-4">
          {@render blocks(part.children)}
        </div>
      </details>
    {:else if part.kind === "quote"}
      <blockquote class={part.className} data-alert={part.alert}>
        {@render blocks(part.children)}
      </blockquote>
    {:else if part.kind === "list"}
      <svelte:element this={part.ordered ? "ol" : "ul"} class="chat-gap">
        {#each part.items as item, at (at)}
          <li class={item.className} data-marker={item.marker} data-pad={item.pad || undefined}>
            <div class="li-body chat-gap flex flex-col">
              <span class="li-marker" data-pad={item.pad || undefined}>{item.marker}&nbsp;</span>
              {@render blocks(item.children)}
            </div>
          </li>
        {/each}
      </svelte:element>
    {:else if part.kind === "front"}
      {#if part.rows}
        <FrontMatter rows={part.rows} />
      {/if}
    {:else if part.kind === "notes"}
      <ol class="md-notes">
        {#each part.items as note (note.number)}
          <li data-marker="{note.number}." data-anchor={noteAnchor(note.number)}>
            <div class="li-body chat-gap flex flex-col">
              <span class="li-marker">{note.number}.&nbsp;</span>
              {@render blocks(note.children)}
            </div>
          </li>
        {/each}
      </ol>
    {:else}
      {@html part.html}
    {/if}
  {/each}
{/snippet}

{#if externalLink}
  <ExternalLinkDialog url={externalLink} onDismiss={() => (externalLink = null)} />
{/if}
