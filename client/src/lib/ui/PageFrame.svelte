<script lang="ts">
  import { untrack } from "svelte";
  import { isInstallLink } from "$lib/data/installRequest";
  import { serverStatus } from "$lib/data/serverStatus.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import UnshownFile from "$lib/screens/shared/UnshownFile.svelte";
  import { backend } from "$lib/services/backend.svelte";
  import { pageSandbox, pageSrc } from "$lib/services/pageSource";
  import ActionButton from "./ActionButton.svelte";
  import CenteredProgress from "./CenteredProgress.svelte";
  import ExternalLinkDialog from "./ExternalLinkDialog.svelte";
  import MissingFile from "./MissingFile.svelte";
  import ServerUnavailable from "./ServerUnavailable.svelte";
  import { frameScrollbars, themedPage } from "./frameScrollbars.svelte";
  import { framePage, zoomedFrameName } from "./framePage.svelte";
  import { SHARED_HOLDER } from "./menuSurface";
  import { EXTERNAL_LINK, openWebLink } from "./webLink";

  const CHANNEL = "cconnect-frame";

  const followable = (link: unknown): link is string =>
    typeof link === "string" && (EXTERNAL_LINK.test(link) || isInstallLink(link)) && navigator.userActivation?.isActive !== false;

  interface FrameNotice {
    shown?: boolean;
    missing?: string;
    menu?: { x: number; y: number };
    link?: string;
    escape?: boolean;
    leaves?: { pressed: boolean };
  }

  interface Props {
    url: string;
    name: string;
    title: string;
    zoomable?: boolean;
    class?: string;
  }

  const { url, name, title, zoomable = false, class: className = "" }: Props = $props();

  let frame = $state<HTMLIFrameElement | null>(null);
  let opening = $state(0);
  let missing = $state(false);
  let refused = $state(false);
  let shown = $state(false);
  let renewing = false;
  let moving = true;
  let wasOffline = false;
  let menuOffered = false;
  let externalLink = $state<string | null>(null);

  const offline = $derived(backend.profileOf(url)?.id === backend.active?.id && serverStatus.unavailable);

  const reopen = () => {
    missing = false;
    shown = false;
    opening++;
  };

  $effect.pre(() => {
    void url;
    moving = true;
    refused = false;
  });

  $effect(() => {
    if (offline) wasOffline = true;
    else if (wasOffline) {
      wasOffline = false;
      untrack(reopen);
    }
  });

  $effect(() => {
    const onMessage = (event: MessageEvent) => {
      if (!frame || event.source !== frame.contentWindow) return;
      const notice = (event.data as Record<string, FrameNotice> | null)?.[CHANNEL];
      if (notice?.shown) {
        shown = true;
        moving = false;
        renewing = false;
        menuOffered = !!frame.closest(SHARED_HOLDER);
        frame.contentWindow?.postMessage({ [CHANNEL]: { menu: menuOffered, links: true } }, "*");
      }
      const point = notice?.menu;
      const focused = document.activeElement === frame;
      if (menuOffered && point && Number.isFinite(point.x) && Number.isFinite(point.y) && focused) {
        const box = frame.getBoundingClientRect();
        const within = (value: number, size: number) => Math.min(Math.max(value, 0), size);
        const at = { clientX: box.left + within(point.x, box.width), clientY: box.top + within(point.y, box.height) };
        frame.blur();
        frame.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, button: 2, ...at }));
      }
      if (followable(notice?.link)) openWebLink(notice.link, false, (link) => (externalLink = link));
      if (notice?.escape && focused) frame.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true, cancelable: true }));
      if (notice?.leaves && !moving) {
        if (notice.leaves.pressed) reopen();
        else refused = true;
      }
      if (notice?.missing === "page" && !renewing) {
        renewing = true;
        reopen();
      } else if (notice?.missing) missing = true;
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  });
</script>

<div class="relative {className}">
  {#if !refused}
    {#key opening}
      <iframe
        bind:this={frame}
        name={zoomable ? untrack(zoomedFrameName) : undefined}
        {@attach pageSrc(() => ({ url, name, transform: themedPage, onerror: () => (missing = true) }))}
        {@attach frameScrollbars}
        {@attach framePage(zoomable)}
        {title}
        sandbox={pageSandbox}
        referrerpolicy="no-referrer"
        onload={(event) => (shown ||= event.currentTarget.hasAttribute("src"))}
        class="size-full border-0 {offline || missing || !shown ? 'invisible' : ''}"
      ></iframe>
    {/key}
  {/if}
  {#if offline}
    <ServerUnavailable class="absolute inset-0" />
  {:else if refused}
    <UnshownFile {url} filename={name} failure="unsupported" class="absolute inset-0" />
  {:else if missing}
    <MissingFile filename={name} class="absolute inset-0">
      {#snippet action()}
        <ActionButton text={t("RETRY")} onclick={reopen} />
      {/snippet}
    </MissingFile>
  {:else if !shown}
    <CenteredProgress class="absolute inset-0" />
  {/if}
</div>
{#if externalLink}
  <ExternalLinkDialog url={externalLink} onDismiss={() => (externalLink = null)} />
{/if}
