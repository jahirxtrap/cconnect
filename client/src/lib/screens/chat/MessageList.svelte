<script lang="ts">
  import FileSearch from "@lucide/svelte/icons/file-search";
  import { flushSync, tick, untrack } from "svelte";
  import type { ApiRetry } from "$lib/data/apiRetry";
  import {
    isPending,
    WAITING_STATUS as WAITING,
    type BackgroundTask,
    type ChatMessage,
    type InteractionData,
    type Resume,
    type ScrollAnchor,
  } from "$lib/data/chatModels";
  import { settings } from "$lib/data/settings.svelte";
  import { dayIndex } from "$lib/data/time";
  import { t } from "$lib/i18n/index.svelte";
  import { afterPaint } from "$lib/platform/afterPaint";
  import { copyText } from "$lib/platform/clipboard";
  import { findText, rangeOver, selectRange, tightRange } from "$lib/platform/selection";
  import { speech, speechKey } from "$lib/platform/speech.svelte";
  import { plainTextSharing, sharePlainText } from "$lib/services/sharedFiles";
  import type { SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { withoutBlocks } from "$lib/markdown/render";
  import ModInline from "$lib/screens/mods/ModInline.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import type { ModPlaced } from "$lib/data/modModels";
  import type { BlockExpansion } from "./blockExpansion.svelte";
  import ChatScroller from "./ChatScroller.svelte";
  import { capture } from "./capture.svelte";
  import { CHAT_COLUMN_CLASS } from "./paneChrome";
  import Collapsible from "./blocks/Collapsible.svelte";
  import ChatSeparator from "./blocks/ChatSeparator.svelte";
  import { gapAbove, gapBelow, NO_GAP, rowGap, type GapRole } from "./blocks/gaps";
  import MessageItem from "./blocks/MessageItem.svelte";
  import type { ReplyHandlers } from "./blocks/ReplyActions.svelte";
  import type { QuoteLinks } from "./blocks/ReplyQuote.svelte";
  import { rowSite } from "./blocks/rowSite";
  import RunBlock from "./blocks/RunBlock.svelte";
  import StatusProgress from "./blocks/StatusProgress.svelte";
  import WaitingBlock from "./blocks/WaitingBlock.svelte";
  import type { Running } from "./activityLook";
  import { foldedRuns, rowRunning, runningIn, runSummary, stepRuns, thought, type ToolRun } from "./toolRuns";
  import { provideRowExpansion, rowsOf } from "./blocks/rowExpansion";
  import { provideTimings } from "./blocks/timings";

  const FIRST_ROWS = 10;
  const ROWS_ABOVE = 4;
  const MOST_ROWS = 40;
  const STEP_BUDGET_MS = 10;
  const PLACED_START = "";
  const PLACED_END = "\n";
  const REPLYABLE: ChatMessage["role"][] = ["user", "assistant"];
  const AFTERWORD: ChatMessage["role"][] = ["notice", "hook", "notification", "info", "system", "usage", "session_info", "plugin_message"];

  interface Visibility {
    thinking: string;
    toolUse: string;
    fileChange: string;
    compact: string;
    steps: boolean;
    timings: boolean;
  }

  interface Props {
    messages: ChatMessage[];
    pendingToolIds: string[];
    backgroundTasks: BackgroundTask[];
    onSeekTask: (task: BackgroundTask) => void;
    streaming: boolean;
    busy: boolean;
    compacting: boolean;
    streamStatus: string | null;
    apiRetry: ApiRetry | null;
    visibility: Visibility;
    onAnswer: (requestId: string, optionId: string) => void;
    onLoadOlder: () => void;
    onEarlier?: (() => void) | null;
    earlierLoading?: boolean;
    follow?: boolean;
    onSharedLink: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
    onSuggest?: SuggestionPicker | null;
    sessionId: string | null;
    expansion: BlockExpansion;
    savedTop: number;
    savedAnchor?: ScrollAnchor | null;
    onScrollTop: (top: number) => void;
    onAnchor?: ((anchor: ScrollAnchor) => void) | null;
    component: import("svelte").Snippet<[InteractionData, (grow: () => void, anchor: HTMLElement | null) => void]>;
    bottomInset?: number;
    mods?: ModSurface | null;
    timestamps?: boolean;
    replies?: ReplyCommands | null;
    quoted?: QuoteLinks | null;
    repliesBusy?: boolean;
    onResume?: ((resume: Resume) => void) | null;
    onOpenQueued?: ((id: string) => void) | null;
    column?: boolean;
    title?: string;
  }

  interface ReplyCommands {
    fork: (reply: ChatMessage) => void;
    reply: (id: string, part: string | null) => void;
  }

  let {
    column = false,
    messages,
    pendingToolIds,
    backgroundTasks,
    onSeekTask,
    streaming,
    busy,
    compacting,
    streamStatus,
    apiRetry,
    visibility,
    onAnswer,
    onLoadOlder,
    onEarlier = null,
    earlierLoading = false,
    follow = $bindable(true),
    onSharedLink,
    onSharedMenu = null,
    onSuggest = null,
    sessionId,
    expansion,
    savedTop,
    savedAnchor = null,
    onScrollTop,
    onAnchor = null,
    component,
    bottomInset = 0,
    mods = null,
    timestamps = true,
    replies = null,
    quoted = null,
    repliesBusy = false,
    onResume = null,
    onOpenQueued = null,
    title = t("APP_NAME"),
  }: Props = $props();

  const openQueued = (id: string | null) => (id !== null && onOpenQueued ? () => onOpenQueued(id) : null);

  provideTimings(() => visibility.timings);

  const modeFor = (role: ChatMessage["role"]) =>
    role === "thinking"
      ? visibility.thinking
      : role === "tool" || role === "tool_result" || role === "agent" || role === "program"
        ? visibility.toolUse
        : role === "file_change"
          ? visibility.fileChange
          : role === "compact"
            ? visibility.compact
            : "full";

  const visible = $derived(messages.filter((item) => modeFor(item.role) !== "off"));

  let firstShown = $state<number | null>(null);
  let lastShown = $state<number | null>(null);
  let windowed: string | null | undefined;
  let restore: ScrollAnchor | null = null;
  let stepRows = FIRST_ROWS;
  let scheduled = false;
  let anchoring = false;
  let alive = true;

  const from = $derived(firstShown === null ? 0 : Math.max(0, visible.findIndex((item) => item.id === firstShown)));
  const to = $derived((lastShown === null ? 0 : visible.findIndex((item) => item.id === lastShown) + 1) || visible.length);
  const shown = $derived(from || to < visible.length ? visible.slice(from, to) : visible);

  const openWindow = () => {
    const atEnd = follow || (windowed !== undefined && windowed !== sessionId);
    const anchor = atEnd ? null : savedAnchor;
    const at = anchor ? visible.findIndex((item) => item.id === anchor.id) : -1;
    windowed = sessionId;
    firstShown = null;
    lastShown = null;
    restore = null;
    if (!atEnd && at < 0) return;
    const start = atEnd ? visible.length - FIRST_ROWS : at - ROWS_ABOVE;
    const end = atEnd ? visible.length : at + FIRST_ROWS;
    if (start > 0) firstShown = visible[start].id;
    if (end < visible.length) lastShown = visible[end - 1].id;
    restore = anchor;
  };

  let filled = untrack(() => visible.length > 0);
  if (filled) untrack(openWindow);

  const backgroundIds = $derived(backgroundTasks.map((task) => task.id));

  const status = $derived(
    compacting ? "compacting" : streamStatus === "retrying" ? streamStatus : null,
  );

  const waiting = $derived(!status && streamStatus === WAITING);

  const tail = $derived<GapRole | null>(waiting ? WAITING : status ? "status" : null);

  const roleAfter = (index: number): GapRole | null => visible[index + 1]?.role ?? tail;

  const resumableAt = $derived(streaming ? -1 : visible.findLastIndex((item) => !AFTERWORD.includes(item.role)));

  const speakKey = (item: ChatMessage) => speechKey(sessionId, item.id);

  const replyEnds = $derived.by(() => {
    const ends = new Set<number>();
    let open = !busy;
    for (let index = visible.length - 1; index >= 0; index--) {
      const item = visible[index];
      if (item.role === "user") {
        open = true;
      } else if (item.role === "assistant" && !item.ephemeral && item.text.trim()) {
        if (open) ends.add(index);
        open = false;
      } else if (!AFTERWORD.includes(item.role)) {
        open = false;
      }
    }
    return ends;
  });

  interface Picked {
    text: string;
    first: number;
    last: number;
    range: Range;
  }

  let picked = $state<Picked | null>(null);
  let armed: Picked | null = null;

  const midOf = (node: Node): number | null => {
    const value = (node instanceof Element ? node : node.parentElement)?.closest("[data-mid]")?.getAttribute("data-mid");
    return value ? Number(value) : null;
  };

  const onselectionchange = () => {
    const selection = window.getSelection();
    const text = selection?.toString() ?? "";
    const range = selection && !selection.isCollapsed && selection.rangeCount && text.trim() ? tightRange(selection.getRangeAt(0)) : null;
    if (!range || !scroller?.holds(range.commonAncestorContainer)) {
      picked = null;
      return;
    }
    const first = visible.findIndex((item) => item.id === midOf(range.startContainer));
    const last = visible.findIndex((item) => item.id === midOf(range.endContainer));
    picked = first >= 0 && last >= 0 ? { text: text.trim(), first, last, range } : null;
  };

  const turnStart = (index: number) => {
    for (let at = index - 1; at >= 0; at--) if (visible[at].role === "user") return at;
    return 0;
  };

  const selectionKey = (item: ChatMessage) => `${speakKey(item)}:selection`;

  const toggleSpeech = (item: ChatMessage) => {
    const chosen = armed;
    armed = null;
    if (speech.speaking === speakKey(item) || speech.speaking === selectionKey(item)) speech.stop();
    else if (chosen) speech.speakText(selectionKey(item), chosen.text);
    else speech.speakMarkdown(speakKey(item), item.text);
  };

  const takeArmed = () => {
    const chosen = armed;
    armed = null;
    return chosen;
  };

  const captureReply = (item: ChatMessage) => {
    const chosen = takeArmed();
    if (chosen && capture.openSelection(chosen.range, title)) return;
    const row = rowOf(item);
    if (row) capture.openRow(row, title);
  };

  const lastReplyAt = $derived(Math.max(-1, ...replyEnds));

  const selectionSpeech = $derived.by(() => {
    const keys: (string | null)[] = [];
    let bar: string | null = null;
    for (let index = visible.length - 1; index >= 0; index--) {
      if (replyEnds.has(index)) bar = selectionKey(visible[index]);
      keys[index] = bar;
      if (visible[index].role === "user") bar = null;
    }
    return keys;
  });

  const replyOf = (item: ChatMessage, index: number): ReplyHandlers | null => {
    if (!replyEnds.has(index)) return null;
    const target = item.uuid;
    const last = index === lastReplyAt;
    const start = turnStart(index);
    const selected = picked && picked.first >= start && picked.last <= index ? picked : null;
    return {
      speaking: speech.speaking === speakKey(item) || speech.speaking === selectionKey(item),
      selection: selected !== null,
      onArm: () => (armed = selected),
      onCopy: () => void copyText(withoutBlocks(item.text)),
      onShare: plainTextSharing() ? () => void sharePlainText(withoutBlocks(item.text)) : null,
      onSpeak: speech.available ? () => toggleSpeech(item) : null,
      onFork: replies && item.beforeCompaction === null && (item.uuid || last) ? () => replies.fork(item) : null,
      forkReady: !repliesBusy,
      onReply: replies && target ? () => replies.reply(target, takeArmed()?.text ?? null) : null,
      onCapture: () => captureReply(item),
    };
  };

  const lastUserAt = $derived(
    visible.reduce((last, item, index) => (item.role === "user" ? index : last), -1),
  );

  const runningAt = (item: ChatMessage, index: number): Running =>
    item.role === "thinking" || item.role === "working" || item.role === "assistant"
      ? index === visible.length - 1 && streaming && tail === null && !thought(item)
      : runningIn([item], pendingToolIds, backgroundIds);

  let openGroups = $state<Record<string, boolean>>({});

  const placedRows = $derived.by(() => {
    const placed = mods?.state.surface ? mods.state.placed : [];
    const anchors = new Map(visible.filter((item) => item.uuid).map((item) => [item.uuid, String(item.id)] as const));
    const rows = new Map<string, ModPlaced[]>();
    for (const row of placed) {
      const at = row.afterUuid === null ? PLACED_START : (anchors.get(row.afterUuid) ?? PLACED_END);
      rows.set(at, [...(rows.get(at) ?? []), row]);
    }
    return rows;
  });

  const runs = $derived(visibility.steps ? stepRuns(visible) : mods?.state.surface ? foldedRuns(visible) : []);
  const runOf = $derived(new Map(runs.flatMap((run) => run.members.map((id) => [id, run] as const))));

  const activeRun = $derived.by(() => {
    const run = streaming && tail === null ? runs.at(-1) : undefined;
    if (!run) return null;
    const last = visible.findLastIndex((item) => item.id === run.members.at(-1));
    return visible.slice(last + 1).every((item) => item.role === "working" || item.role === "thinking") ? run.id : null;
  });

  const runActive = (run: ToolRun) => run.id === activeRun;

  const runRunning = (run: ToolRun): Running => runActive(run) || runningIn(run.rows, pendingToolIds, backgroundIds);

  const runOpen = (run: ToolRun) => expansion.isOpen(run.id, run.members.some((id) => expansion.isOpen(id)));

  const groupProps = (run: ToolRun) => ({
    calls: run.calls.map((call) => ({
      tool_use_id: call.toolUseId ?? String(call.id),
      tool: call.toolName ?? "",
      input: call.text,
      isRunning: !!call.toolUseId && (pendingToolIds.includes(call.toolUseId) || backgroundIds.includes(call.toolUseId)),
      isErrored: call.toolFailed,
      isInterrupted: false,
      ...(call.result === null || call.result === undefined ? {} : { output: call.result }),
    })),
    isActive: runActive(run),
    isExpanded: run.kind === "folded" || runOpen(run),
    isCallsOnly: true,
  });

  const groupFolded = (run: ToolRun) =>
    run.kind === "folded" && mods?.drawing("ToolGroup", run.id)?.props?.isExpanded === false;

  const groupHides = (run: ToolRun, id: number) =>
    id !== run.anchor &&
    (run.kind !== "folded" || !!mods?.tree("ToolGroup", run.id) || (groupFolded(run) && !openGroups[run.id]));

  const modGroup = (run: ToolRun) => !!mods && (run.kind === "steps" || run.kind === "folded");

  const rowTree = (item: ChatMessage | undefined) => {
    const site = item ? rowSite(item) : null;
    return !!item && !!site && !!mods?.tree(site, String(item.id));
  };

  const carded = (item: ChatMessage | undefined) => {
    const run = item ? runOf.get(item.id) : undefined;
    return (!!run && !!mods?.tree("ToolGroup", run.id)) || rowTree(item);
  };

  const spacedAt = (index: number) => {
    const item = visible[index];
    const prev = visible[index - 1];
    const run = runOf.get(item.id);
    const inside = !!run && !!prev && runOf.get(prev.id) === run;
    return inside ? rowTree(item) || rowTree(prev) : carded(item) || carded(prev);
  };

  const groupSpacing = (run: ToolRun, index: number, glued: boolean) => {
    if (!mods?.tree("ToolGroup", run.id) && !groupFolded(run)) return undefined;
    const last = visible.findIndex((item) => item.id === run.members.at(-1));
    const gap = gapAbove(visible[index - 1]?.role ?? null, visible[index].role);
    const top = glued ? NO_GAP : rowGap(visible[index - 1]?.role ?? null, visible[index].role, gap, spacedAt(index));
    const bottom = gapBelow(roleAfter(last));
    return `padding-top: ${top}; padding-bottom: ${bottom}`;
  };

  let scroller = $state<ChatScroller | null>(null);

  const rowOf = (item: ChatMessage) => scroller?.find(`[data-mid="${item.id}"]`) ?? null;

  const bodyOf = (row: HTMLElement) => row.lastElementChild ?? row;

  const responseRows = (index: number) => {
    const start = turnStart(index);
    const from = visible[start].role === "user" ? start + 1 : start;
    const next = visible.findIndex((item, at) => at > index && item.role === "user");
    return visible
      .slice(from, next < 0 ? undefined : next)
      .map(rowOf)
      .filter((row) => row !== null);
  };

  const partIn = (index: number, row: HTMLElement, part: string) =>
    findText(visible[index].role === "user" ? [row] : responseRows(index), part);

  const textOf = (row: HTMLElement) => row.querySelector("[data-reply-text]") ?? row.querySelector("[data-bubble]");

  const shownRowOf = (id: number) => {
    const run = runOf.get(id);
    return run && groupHides(run, id) ? run.anchor : id;
  };

  const shownRow = (id: number) => {
    const index = visible.findIndex((item) => item.id === id);
    return { index, row: index < 0 ? null : rowOf(visible[index]) };
  };

  const showAbove = (rows: number) => {
    const gap = scroller?.tailGap() ?? 0;
    const next = Math.max(0, from - rows);
    flushSync(() => (firstShown = next > 0 ? visible[next].id : null));
    scroller?.holdTail(gap);
  };

  const showBelow = (rows: number) => {
    const next = to + rows;
    flushSync(() => (lastShown = next < visible.length ? visible[next - 1].id : null));
  };

  const showMore = (rows: number) => (lastShown === null ? showAbove(rows) : showBelow(rows));

  const partial = () => firstShown !== null || lastShown !== null;

  const fill = () => {
    scheduled = false;
    if (!alive || !partial()) return;
    const started = performance.now();
    showMore(stepRows);
    const spent = Math.max(1, performance.now() - started);
    stepRows = Math.min(MOST_ROWS, Math.max(1, Math.round((stepRows * STEP_BUDGET_MS) / spent)));
  };

  const uncover = async (id: number) => {
    const index = visible.findIndex((item) => item.id === id);
    if (index < 0) return;
    if (index >= to) showBelow(index - to + 1);
    if (index < from) showAbove(from - index);
    await tick();
  };

  $effect.pre(() => {
    const now = visible.length > 0;
    if (now && !filled) untrack(openWindow);
    filled = now;
  });

  $effect(() => {
    if (!partial()) return;
    if (from === 0) firstShown = null;
    if (to === visible.length) lastShown = null;
    if (!partial()) return;
    void tick().then(() => {
      if (!alive || !partial()) return;
      if (scroller?.short()) showMore(FIRST_ROWS);
      else if (!scheduled) {
        scheduled = true;
        afterPaint(fill);
      }
    });
  });

  $effect(() => {
    void shown;
    const anchor = restore;
    if (!anchor) return;
    void tick().then(() => {
      const row = scroller?.find(`[data-mid="${anchor.id}"]`);
      if (!row || restore !== anchor) return;
      restore = null;
      scroller?.holdRow(row, anchor.offset);
    });
  });

  $effect(() => () => (alive = false));

  const scrolled = (top: number) => {
    onScrollTop(top);
    if (!onAnchor || follow || anchoring) return;
    anchoring = true;
    requestAnimationFrame(() => {
      anchoring = false;
      const row = alive ? scroller?.firstInView() : null;
      const id = row?.getAttribute("data-mid");
      if (row && id && scroller) onAnchor({ id: Number(id), offset: scroller.rowOffset(row) });
    });
  };

  export const showBlock = async (target: number, call: string | null = null) => {
    const id = shownRowOf(target);
    await uncover(id);
    const run = runOf.get(target);
    expansion.set(run?.anchor === id ? run.id : id, true);
    await tick();
    const { row } = shownRow(id);
    if (!scroller || !row) return;
    const member =
      (call ? row.querySelector(`[data-tool="${CSS.escape(call)}"]`) : null) ??
      (id === target ? null : row.querySelector(`[data-row="${target}"]`));
    if (member) scroller.bringToTop(member, row.querySelector("[data-block-head]")?.getBoundingClientRect().height ?? 0);
    else scroller.bringToTop(bodyOf(row));
  };

  export const reveal = async (target: number, part: string | null = null) => {
    const id = shownRowOf(target);
    const at = visible.findIndex((item) => item.id === id);
    if (at >= 0) await uncover(visible[turnStart(at)].id);
    await tick();
    const { index, row } = shownRow(id);
    if (!scroller || !row) return;
    const text = textOf(row);
    const range = part === null ? text && rangeOver(text) : partIn(index, row, part);
    const chip =
      range || part === null
        ? null
        : [...row.querySelectorAll<HTMLElement>("[data-suggestion]")].find((node) => node.dataset.suggestion === part);
    scroller.bringToTop(chip ?? bodyOf(row));
    if (!range) return;
    if (!scroller.inView(range)) scroller.bringToTop(range);
    selectRange(range);
  };
  let lastId: number | null = null;
  let headId: number | null = null;
  let shownSession: string | null = untrack(() => sessionId);
  let heldFromEnd: number | null = null;

  const grow = (change: () => void) => void scroller?.grow(change);

  provideRowExpansion(rowsOf(() => expansion, grow));

  const toggleGroup = (id: string) => grow(() => (openGroups[id] = !openGroups[id]));

  const newDays = $derived.by(() => {
    const opened = new Set<number>();
    if (!timestamps || !settings.showTimestamps) return opened;
    let latest: number | null = null;
    for (const item of visible) {
      if (item.timestamp === null) continue;
      const day = dayIndex(item.timestamp);
      if (latest !== null && day <= latest) continue;
      opened.add(item.id);
      latest = day;
    }
    return opened;
  });

  $effect.pre(() => {
    const head = messages[0]?.id ?? null;
    const previous = headId;
    headId = head;
    if (previous === null || head === null || head === previous) return;
    heldFromEnd = scroller?.tailGap() ?? null;
  });

  $effect(() => {
    void messages;
    if (heldFromEnd === null) return;
    const gap = heldFromEnd;
    heldFromEnd = null;
    scroller?.holdTail(gap);
  });

  $effect(() => {
    const id = sessionId;
    if (id === shownSession) return;
    shownSession = id;
    scroller?.scrollToEnd();
  });

  $effect(() => {
    void messages.length;
    void compacting;
    void streamStatus;
    if (follow) scroller?.scrollToEnd();
  });

  $effect(() => {
    const last = messages.at(-1);
    const id = last?.id ?? null;
    if (id === lastId) return;
    lastId = id;
    if (!last || last.role !== "interaction" || !last.interaction || !isPending(last.interaction)) return;
    scroller?.scrollToEnd();
  });

  $effect(() => {
    const top = untrack(() => savedTop);
    const following = untrack(() => follow);
    const anchored = restore !== null;
    void tick().then(() => {
      if (following) scroller?.scrollToEnd();
      else if (!anchored) scroller?.holdAt(top);
    });
  });
</script>

{#snippet nothing(_shown: Record<string, unknown>)}{/snippet}

{#snippet placedAt(anchor: string)}
  {#if mods}
    {#each placedRows.get(anchor) ?? [] as placed (placed.requestId)}
      <div class={mods.tree("Placed", placed.requestId) ? "pt-(--chat-gap-sm)" : ""}>
        <ModInline {mods} component="Placed" instanceId={placed.requestId} props={{ id: placed.id, plugin: placed.plugin }} engine={nothing} inset />
      </div>
    {/each}
  {/if}
{/snippet}

{#snippet row(item: ChatMessage, index: number, separated: boolean)}
  <MessageItem
    message={item}
    prevRole={visible[index - 1]?.role ?? null}
    nextRole={roleAfter(index)}
    running={runningAt(item, index)}
    runningRow={item.role === "program" ? rowRunning(pendingToolIds, backgroundIds, runningAt(item, index) === true) : null}
    gluedTop={separated}
    spaced={spacedAt(index)}
    labelMode={modeFor(item.role) === "label"}
    expanded={expansion.isOpen(item.id)}
    onToggle={() => scroller?.toggleBlock(item.id, expansion)}
    onGrow={grow}
    {onAnswer}
    {onSharedLink}
    {onSharedMenu}
    onSuggest={index > lastUserAt ? onSuggest : null}
    {component}
    {mods}
    {timestamps}
    reply={replyOf(item, index)}
    {quoted}
    onResume={index === resumableAt ? onResume : null}
    onQueued={openQueued(item.queued)}
  />
{/snippet}

{#snippet runBlock(run: ToolRun, index: number, separated: boolean)}
  {@const before = visible[index - 1]?.role ?? null}
  {@const last = visible.findIndex((member) => member.id === run.members.at(-1))}
  <div
    class="w-full"
    style="padding-top: {separated ? NO_GAP : rowGap(before, 'tool', gapAbove(before, 'tool'), spacedAt(index))}; padding-bottom: {gapBelow(roleAfter(last))}"
  >
    <RunBlock
      {run}
      running={runRunning(run)}
      active={runActive(run)}
      pendingIds={pendingToolIds}
      {backgroundIds}
      expanded={runOpen(run)}
      onToggle={() => scroller?.toggleBlock(run.anchor, expansion, run.id, runOpen(run))}
      onRowToggle={() => expansion.hold(run.id, true)}
      labelMode={(role) => modeFor(role) === "label"}
      {onSharedLink}
      {onSharedMenu}
    />
  </div>
{/snippet}

<ChatScroller
  bind:this={scroller}
  bind:follow
  hasContent={visible.length > 0}
  {bottomInset}
  dock
  contentClass={column ? CHAT_COLUMN_CLASS : ""}
  onScroll={scrolled}
  onNearTop={firstShown === null ? onLoadOlder : null}
>
    {#if !visible.length && onEarlier}
      <ChatSeparator {onEarlier} loading={earlierLoading} />
    {/if}
    {@render placedAt(PLACED_START)}
    {#each shown as item, offset (item.id)}
      {@const index = from + offset}
      {@const run = runOf.get(item.id)}
      {#if !run || !groupHides(run, item.id)}
        {@const dated = newDays.has(item.id)}
        {@const earlier = index === 0 ? onEarlier : null}
        {@const separated = dated || earlier !== null}
        <div
          data-mid={item.id}
          data-reply={replies && REPLYABLE.includes(item.role) && !item.ephemeral ? item.uuid : null}
          data-speech={selectionSpeech[index]}
        >
          {#if separated}
            <ChatSeparator millis={dated ? (item.timestamp ?? 0) : null} onEarlier={earlier} loading={earlierLoading} />
          {/if}
          {#if run?.anchor === item.id && !modGroup(run)}
            {@render runBlock(run, index, separated)}
          {:else if mods && run?.anchor === item.id}
            {#snippet group(shown: Record<string, unknown>)}
              {#if mods?.tree("ToolGroup", run.id)}
                {#each run.members as id (id)}
                  {@const at = visible.findIndex((member) => member.id === id)}
                  {#if at >= 0}
                    {@render row(visible[at], at, at === index && separated)}
                  {/if}
                {/each}
              {:else if run.kind !== "folded"}
                {@render runBlock(run, index, separated)}
              {:else if shown.isExpanded === false}
                <Collapsible
                  label={runSummary(run, visibility.timings)}
                  icon={FileSearch}
                  running={runActive(run)}
                  expanded={!!openGroups[run.id]}
                  onToggle={() => toggleGroup(run.id)}
                />
                {#if openGroups[run.id]}
                  {@render row(item, index, true)}
                {/if}
              {:else}
                {@render row(item, index, separated)}
              {/if}
            {/snippet}
            <div style={groupSpacing(run, index, separated)}>
              <ModInline {mods} component="ToolGroup" instanceId={run.id} props={groupProps(run)} engine={group} inset />
            </div>
          {:else}
            {@render row(item, index, separated)}
          {/if}
        </div>
      {/if}
      {@render placedAt(String(item.id))}
    {/each}
    {@render placedAt(PLACED_END)}
    {#if waiting && lastShown === null}
      {@const before = visible.at(-1)?.role ?? null}
      <div
        style="padding-top: {rowGap(before, WAITING, gapAbove(before, WAITING), carded(visible.at(-1)))}; padding-bottom: {gapBelow(null)}"
      >
        <WaitingBlock
          tasks={backgroundTasks}
          onSeek={onSeekTask}
          expanded={expansion.isOpen(WAITING)}
          onToggle={() => void scroller?.grow(() => expansion.set(WAITING, !expansion.isOpen(WAITING)))}
        />
      </div>
    {:else if status && lastShown === null}
      {@const before = visible.at(-1)?.role ?? null}
      <div
        style="padding-top: {rowGap(before, 'status', gapAbove(before, 'status'), carded(visible.at(-1)))}; padding-bottom: {gapBelow(null)}"
      >
        <StatusProgress kind={status} retry={status === "retrying" ? apiRetry : null} />
      </div>
    {/if}
</ChatScroller>

<svelte:document {onselectionchange} />
