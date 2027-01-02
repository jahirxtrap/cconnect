<script lang="ts">
  import { onAnimationFrame } from "svelte";
  import { theme } from "$lib/design/theme.svelte";
  import { dismissPdfScreen, pdfScreenLayer, presentPdfScreen, type PagePlace } from "$lib/platform/androidPdf";
  import { boundsOf, BrowserLayer, coverOf } from "$lib/screens/browser/browserLayer";
  import type { DeviceBounds } from "$lib/screens/browser/deviceBrowser.svelte";
  import { arrivesLater, serveFile, type ServedFile } from "$lib/services/mediaSource";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import { outsideLinks } from "$lib/ui/outsideLinks.svelte";
  import type { DocumentTools } from "./documentTools.svelte";

  interface Props {
    url: string;
    tools: DocumentTools;
    onerror: (missing: boolean) => void;
  }

  const { url, tools, onerror }: Props = $props();

  const SEE_THROUGH = "pdf-screen";

  let surface = $state<HTMLDivElement | null>(null);
  let ready = $state(false);

  $effect(() => {
    const source = url;
    let cancelled = false;
    let served: ServedFile | null = null;
    ready = false;
    void serveFile(source)
      .then(async (file) => {
        served = file;
        if (cancelled) return;
        const follow = (place: PagePlace) => {
          if (!cancelled) tools.place = place;
        };
        const shown = await presentPdfScreen(file.src, theme.current.colors["surface-variant"], follow, outsideLinks.offer);
        if (cancelled) return;
        if (shown) ready = true;
        else onerror(false);
      })
      .catch((error) => {
        if (!cancelled) onerror(arrivesLater(error));
      });
    return () => {
      cancelled = true;
      dismissPdfScreen();
      served?.close();
      tools.place = null;
    };
  });

  $effect(() => {
    const node = surface;
    if (!node || !ready) return;
    const layer = new BrowserLayer(pdfScreenLayer);
    document.documentElement.classList.add(SEE_THROUGH);
    let dirty = true;
    let hole: DeviceBounds | null = null;
    const mark = () => (dirty = true);
    const observer = new MutationObserver(mark);
    observer.observe(document.body, { subtree: true, childList: true, attributes: true });
    window.addEventListener("resize", mark);
    onAnimationFrame(() => {
      const next = boundsOf(node.getBoundingClientRect());
      if (dirty || JSON.stringify(next) !== JSON.stringify(hole)) {
        hole = next;
        dirty = false;
        layer.show(node, hole, hole ? coverOf(node, hole) : []);
      }
    });
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", mark);
      layer.clear();
      document.documentElement.classList.remove(SEE_THROUGH);
    };
  });
</script>

<div bind:this={surface} class="relative min-h-0 flex-1 rounded-panel">
  {#if !ready}
    <CenteredProgress class="absolute inset-0" />
  {/if}
</div>
