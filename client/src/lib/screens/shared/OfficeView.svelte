<script lang="ts">
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Lock from "@lucide/svelte/icons/lock";
  import { untrack } from "svelte";
  import type { OfficeKind } from "$lib/data/previewKind";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import { arrivesLater, fetchBlob } from "$lib/services/mediaSource";
  import { openSharedExternally } from "$lib/services/sharedFiles";
  import Button from "$lib/ui/Button.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import EmptyState from "$lib/ui/EmptyState.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import InputField from "$lib/ui/InputField.svelte";
  import { OWN_LINKS } from "$lib/ui/linkOwner";
  import { pinchWheel } from "$lib/ui/pinchWheel";
  import DocumentFind from "./DocumentFind.svelte";
  import type { DocumentTools } from "./documentTools.svelte";
  import { officeFailure, openOffice, type OfficeDocument, type OfficeFailure } from "./officeEngine";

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
  let typed = $state("");
  let shown: Shown | null = null;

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
    tools.scale = opened.scale();
    if (previous) discard(previous);
    else tools.home = tools.scale;
  };

  const load = async (box: HTMLElement, source: string, secret: string, stopped: () => boolean) => {
    const layer = document.createElement("div");
    layer.className = "invisible absolute inset-0";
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
        inline,
        zoomable,
        onscale: (scale) => {
          if (shown?.document === opened) tools.scale = scale;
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

  $effect(() => () => {
    if (shown) discard(shown);
    shown = null;
  });

  const unlock = () => {
    if (typed) password = typed;
  };
</script>

<div class="relative min-h-0 flex-1 overflow-hidden">
  <div {...OWN_LINKS} bind:this={host} use:pinchWheel={zoomable} class="selectable absolute inset-0"></div>
  {#if tools.finding}
    <DocumentFind {tools} />
  {/if}
  {#if loading}
    <CenteredProgress class="absolute inset-0" />
  {:else if asking}
    <div class="absolute inset-0 flex flex-col items-center justify-center">
      <EmptyState icon={Lock} text={t("DOCUMENT_LOCKED")}>
        {#snippet action()}
          <InputField
            value={typed}
            oninput={(value) => (typed = value)}
            placeholder={t("PASSWORD")}
            error={failure === "rejected" ? t("PASSWORD_WRONG") : null}
            onkeydown={(event) => {
              if (event.key === "Enter") unlock();
            }}
            singleLine
            secret
            autofocus
            class="w-64"
          />
          <Button enabled={typed !== ""} onclick={unlock}>{t("UNLOCK")}</Button>
        {/snippet}
      </EmptyState>
    </div>
  {:else if failure}
    <EmptyState icon={fileIcon(filename)} text={t("DOCUMENT_UNSUPPORTED")} class="absolute inset-0">
      {#snippet action()}
        <Button variant="outlined" onclick={() => openSharedExternally(url, filename)}>
          <ExternalLink size={15} />
          {t("OPEN_EXTERNALLY")}
        </Button>
      {/snippet}
    </EmptyState>
  {/if}
</div>
