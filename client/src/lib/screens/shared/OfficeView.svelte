<script lang="ts">
  import Lock from "@lucide/svelte/icons/lock";
  import { untrack } from "svelte";
  import type { OfficeKind } from "$lib/data/previewKind";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { arrivesLater, fetchBlob } from "$lib/services/mediaSource";
  import { animateScrollLeft } from "$lib/ui/animateScroll";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import ExtensionTag from "$lib/ui/ExtensionTag.svelte";
  import { OWN_LINKS } from "$lib/ui/linkOwner";
  import { pinchWheel } from "$lib/ui/pinchWheel";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import SelectChip from "$lib/ui/SelectChip.svelte";
  import DocumentFind from "./DocumentFind.svelte";
  import type { DocumentTools } from "./documentTools.svelte";
  import { officeFailure, openOffice, type OfficeDocument, type OfficeFailure } from "./officeEngine";
  import OpenExternally from "./OpenExternally.svelte";
  import UnlockView from "./UnlockView.svelte";
  import UnshownFile from "./UnshownFile.svelte";

  interface Props {
    url: string;
    filename: string;
    kind: OfficeKind;
    tools: DocumentTools;
    inline?: boolean;
    onerror: () => void;
  }

  interface Shown {
    document: OfficeDocument;
    layer: HTMLElement;
    detach: () => void;
  }

  const { url, filename, kind, tools, inline = false, onerror }: Props = $props();

  const zoomable = untrack(() => !inline || !layout.mobile);

  let host = $state<HTMLDivElement | null>(null);
  let loading = $state(true);
  let failure = $state<OfficeFailure | null>(null);
  let password = $state("");
  let sheet = $state(0);
  let row = $state<HTMLDivElement | null>(null);
  let shown: Shown | null = null;

  const tabbed = $derived(tools.sheets.length > 1);
  const asking = $derived(failure === "locked" || failure === "rejected");

  const discard = ({ document: opened, layer, detach }: Shown) => {
    detach();
    opened.close();
    layer.remove();
  };

  const place = (opened: OfficeDocument, layer: HTMLElement) => {
    const previous = shown;
    layer.classList.remove("invisible");
    shown = { document: opened, layer, detach: tools.attach(opened) };
    tools.sheets = opened.sheets ?? [];
    tools.scale = opened.scale();
    if (previous) discard(previous);
    else tools.home = tools.scale;
  };

  const load = async (box: HTMLElement, source: string, secret: string, stopped: () => boolean) => {
    const layer = document.createElement("div");
    layer.className = `invisible absolute inset-0 ${kind === "sheet" ? "sheet-viewer" : "page-viewer"}`;
    box.append(layer);
    let opened: OfficeDocument | null = null;
    const drop = () => {
      opened?.close();
      layer.remove();
    };
    try {
      const bytes = await (await fetchBlob(source)).arrayBuffer();
      if (stopped()) return drop();
      opened = await openOffice(kind, layer, bytes, {
        password: secret || undefined,
        zoomable,
        onscale: (scale) => {
          if (shown?.document === opened) tools.scale = scale;
        },
        onplace: (place) => {
          if (!stopped()) tools.place = place;
        },
        onsheet: (index) => {
          if (!stopped()) sheet = index;
        },
      });
      if (stopped()) return drop();
      if (shown) await opened.restore(shown.document.place());
      if (stopped()) return drop();
      place(opened, layer);
      failure = null;
    } catch (error) {
      drop();
      if (stopped()) return;
      if (arrivesLater(error)) onerror();
      else if (!shown) failure = officeFailure(error);
    }
    loading = false;
  };

  $effect(() => {
    const box = host;
    const source = url;
    const secret = password;
    if (!box) return;
    let cancelled = false;
    loading = shown === null;
    untrack(() => void load(box, source, secret, () => cancelled));
    return () => {
      cancelled = true;
    };
  });

  $effect(() => {
    const chip = row?.children[tools.sheets.findIndex(({ index }) => index === sheet)];
    if (row && chip instanceof HTMLElement) void animateScrollLeft(row, chip.offsetLeft - (row.clientWidth - chip.offsetWidth) / 2);
  });

  $effect(() => () => {
    if (shown) discard(shown);
    shown = null;
    tools.place = null;
    tools.sheets = [];
  });
</script>

<div class="relative min-h-0 flex-1 overflow-hidden {tabbed ? 'rounded-b-panel' : ''}">
  <div {...OWN_LINKS} bind:this={host} use:pinchWheel={zoomable} class="selectable absolute inset-0"></div>
  {#if tools.finding}
    <DocumentFind {tools} />
  {/if}
  {#if asking}
    <UnlockView wrong={failure === "rejected"} checking={loading} onUnlock={(typed) => (password = typed)} />
  {:else if loading}
    <CenteredProgress class="absolute inset-0" />
  {:else if failure === "sealed"}
    <EmptyState icon={Lock} text={t("DOCUMENT_LOCKED")} class="absolute inset-0">
      {#snippet action()}
        <OpenExternally {url} {filename} />
      {/snippet}
    </EmptyState>
  {:else if failure === "damaged" || failure === "unsupported"}
    <UnshownFile {url} {filename} {failure} class="absolute inset-0" />
  {/if}
</div>
{#if tabbed}
  <div class="flex shrink-0 items-center gap-2 p-2">
    <div bind:this={row} use:hscrollbar={{ wheel: true }} class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 gap-1.5">
      {#each tools.sheets as { name, index } (index)}
        <SelectChip label={name} selected={index === sheet} onclick={() => void shown?.document.openSheet?.(index)} />
      {/each}
    </div>
    {#if inline}
      <ExtensionTag name={filename} />
    {/if}
  </div>
{/if}
