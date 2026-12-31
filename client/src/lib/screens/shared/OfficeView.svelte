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
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import SelectChip from "$lib/ui/SelectChip.svelte";
  import SelectDialog from "$lib/ui/SelectDialog.svelte";
  import DocumentFind from "./DocumentFind.svelte";
  import DocumentLock from "./DocumentLock.svelte";
  import type { DocumentTools } from "./documentTools.svelte";
  import { officeFailure, openOffice, type OfficeDocument, type OfficeFailure, type OfficeHeading } from "./officeEngine";
  import OpenExternally from "./OpenExternally.svelte";
  import { missingResults } from "./sheetResults";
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
  let given = $state.raw({ password: "" });
  let sheet = $state(0);
  let headings = $state.raw<OfficeHeading[]>([]);
  let listing = $state(false);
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

  const list = async (opened: OfficeDocument) => {
    const found = (await opened.headings?.().catch(() => [])) ?? [];
    if (shown?.document !== opened) return;
    headings = found;
    tools.contents = found.length ? () => (listing = true) : null;
  };

  const draw = async (box: HTMLElement, bytes: ArrayBuffer, password: string, signal: AbortSignal) => {
    const layer = document.createElement("div");
    layer.className = `invisible absolute inset-0 ${kind === "sheet" ? "sheet-viewer" : "page-viewer"}`;
    box.append(layer);
    let opened: OfficeDocument | null = null;
    const drop = () => {
      opened?.close();
      layer.remove();
    };
    try {
      opened = await openOffice(kind, layer, bytes, {
        signal,
        password: password || undefined,
        zoomable,
        shrinks: !layout.mobile,
        onscale: (scale) => {
          if (shown?.document === opened) tools.scale = scale;
        },
        onplace: (place) => {
          if (!signal.aborted) tools.place = place;
        },
        onsheet: (index) => {
          if (!signal.aborted) sheet = index;
        },
      });
      if (signal.aborted) return drop();
      if (shown) await opened.restore(shown.document.place());
      if (signal.aborted) return drop();
      place(opened, layer);
      if (!inline) void list(opened);
    } catch (error) {
      drop();
      throw error;
    }
  };

  const load = async (box: HTMLElement, source: string, password: string, signal: AbortSignal) => {
    try {
      const bytes = await (await fetchBlob(source)).arrayBuffer();
      if (signal.aborted) return;
      const solving = kind === "sheet" ? missingResults(bytes, signal) : null;
      await draw(box, bytes, password, signal);
      if (signal.aborted) return;
      failure = null;
      loading = false;
      const solved = await solving;
      if (solved && !signal.aborted) await draw(box, solved, password, signal);
    } catch (error) {
      if (signal.aborted) return;
      if (arrivesLater(error)) onerror();
      else if (!shown) failure = officeFailure(error);
      loading = false;
    }
  };

  $effect(() => {
    const box = host;
    const source = url;
    const { password } = given;
    if (!box) return;
    const closing = new AbortController();
    loading = shown === null;
    untrack(() => void load(box, source, password, closing.signal));
    return () => closing.abort();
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
    tools.contents = null;
  });
</script>

<div class="relative min-h-0 flex-1 overflow-hidden {tabbed ? 'rounded-b-panel' : ''}">
  <div {...OWN_LINKS} bind:this={host} class="selectable absolute inset-0"></div>
  {#if tools.finding}
    <DocumentFind {tools} />
  {/if}
  {#if loading}
    <CenteredProgress class="absolute inset-0" />
  {:else if asking}
    <DocumentLock {filename} wrong={failure === "rejected"} {inline} onPassword={(password) => (given = { password })} />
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
    <div bind:this={row} {@attach hscrollbar({ wheel: true })} class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 gap-1.5">
      {#each tools.sheets as { name, index } (index)}
        <SelectChip label={name} selected={index === sheet} onclick={() => void shown?.document.openSheet?.(index)} />
      {/each}
    </div>
    {#if inline}
      <ExtensionTag name={filename} />
    {/if}
  </div>
{/if}
{#if listing}
  <SelectDialog
    title={t("DOCUMENT_CONTENTS")}
    options={headings.map(({ label, depth }, index) => ({ value: String(index), label, depth }))}
    selected={String(headings.findLastIndex(({ page }) => page < (tools.place?.at ?? 1)))}
    onSelect={(index) => shown?.document.openPage?.(headings[Number(index)].page)}
    onDismiss={() => (listing = false)}
  />
{/if}
