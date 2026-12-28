<script lang="ts">
  import type { Snippet } from "svelte";
  import { inOneLine } from "$lib/markdown/render";
  import type { IconSource } from "$lib/ui/icons";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import type { Running } from "../activityLook";
  import CallOutcome from "./CallOutcome.svelte";
  import Collapsible from "./Collapsible.svelte";
  import type { HeadStatus } from "./headTones";
  import { peerChats } from "./peerChats";

  interface Props {
    name: string;
    icon: IconSource;
    text: string;
    chat: string | null;
    files?: Snippet | null;
    result?: string | null;
    blockedBy?: string | null;
    resultView?: Snippet<[string]>;
    running?: Running;
    status?: HeadStatus | null;
    labelOnly?: boolean;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
  }

  const {
    name,
    icon,
    text,
    chat,
    files = null,
    result = null,
    blockedBy = null,
    resultView,
    running = false,
    status = null,
    labelOnly = false,
    expanded = null,
    onToggle = null,
  }: Props = $props();

  const openPeer = peerChats();
</script>

<Collapsible label={name} {icon} preview={inOneLine(text)} {status} {labelOnly} action={chat ? openPeer(chat) : null} {running} {expanded} {onToggle}>
  <MarkdownText {text} dense />
  {#if files}
    <div {@attach hscrollbar()} class="{SCROLL_ROW_CLASS} mt-1.5 flex min-w-0 gap-1.5">
      {@render files()}
    </div>
  {/if}
  <CallOutcome {result} {blockedBy} {resultView} />
</Collapsible>
