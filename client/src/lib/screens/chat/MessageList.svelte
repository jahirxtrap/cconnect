<script lang="ts">
  import FileSearch from "@lucide/svelte/icons/file-search";
  import { tick, untrack } from "svelte";
  import type { ApiRetry } from "$lib/data/apiRetry";
  import {
    pendingAsk,
    quotedRow,
    WAITING_STATUS as WAITING,
    type BackgroundTask,
    type ChatMessage,
    type DiffLine,
    type GalleryFile,
    type InteractionData,
    type LiveCalls,
    type Resume,
  } from "$lib/data/chatModels";
  import { editOfPart } from "$lib/data/diffLines";
  import { fileOfPart, sameFile, type ReplyFile } from "$lib/data/replyFile";
  import type { ReplyMark } from "$lib/data/replyTo";
  import { settings } from "$lib/data/settings.svelte";
  import { dayIndex } from "$lib/data/time";
  import { t } from "$lib/i18n/index.svelte";
  import { copyText } from "$lib/platform/clipboard";
  import { findText, rangeOver, selectedText, selectRange, tightRange } from "$lib/platform/selection";
  import { speech, speechKey } from "$lib/platform/speech.svelte";
  import { plainTextSharing, sharePlainText } from "$lib/services/sharedFiles";
  import type { SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { withoutBlocks } from "$lib/markdown/render";
  import ModInline from "$lib/screens/mods/ModInline.svelte";
  import { contextServer } from "$lib/services/serverContext";
  import { holderUrl, SHARED_HOLDER, type MenuPoint } from "$lib/ui/menuSurface";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import type { ModPlaced } from "$lib/data/modModels";
  import type { BlockExpansion } from "./blockExpansion.svelte";
  import type { ChatSpot } from "./chatSpot";
  import ChatScroller from "./ChatScroller.svelte";
  import { capture } from "./capture.svelte";
  import { CHAT_COLUMN_CLASS } from "./paneChrome";
  import Collapsible from "./blocks/Collapsible.svelte";
  import ChatSeparator from "./blocks/ChatSeparator.svelte";
  import ScrollDate from "./ScrollDate.svelte";
  import { gapAbove, gapBelow, NO_GAP, rowGap, type GapRole } from "./blocks/gaps";
  import MessageItem from "./blocks/MessageItem.svelte";
  import type { ReplyHandlers } from "./blocks/ReplyActions.svelte";
  import type { QuoteLinks } from "./blocks/ReplyQuote.svelte";
  import { rowSite } from "./blocks/rowSite";
  import RunBlock from "./blocks/RunBlock.svelte";
  import StatusProgress from "./blocks/StatusProgress.svelte";
  import WaitingBlock from "./blocks/WaitingBlock.svelte";
  import { WAITING_TURN, type Running } from "./activityLook";
  import { foldedRuns, runningIn, runningOf, runSummary, stepRuns, thought, type ToolRun } from "./toolRuns";
  import { provideRowExpansion, rowsOf, startsOpen } from "./blocks/rowExpansion";
  import { provideLiveCalls } from "./blocks/liveCalls";
  import { editIn, editRange, provideEditReplies } from "./blocks/shownEdits";
  import { provideTimings } from "./blocks/timings";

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
    calls: LiveCalls;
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
    onSharedLink: (url: string, filename: string, gallery: GalleryFile[] | undefined, answered: string | null) => void;
    onSharedMenu: (url: string, filename: string, at: MenuPoint | null, answered: string | null) => void;
    onSuggest?: SuggestionPicker | null;
    sessionId: string | null;
    expansion: BlockExpansion;
    spot: ChatSpot | null;
    onSpot: (spot: ChatSpot | null) => void;
    times?: number[];
    onTimes?: (() => void) | null;
    seekingDay?: boolean;
    onSeekDay?: ((at: number) => Promise<boolean>) | null;
    component: import("svelte").Snippet<[InteractionData]>;
    bottomInset?: number;
    mods?: ModSurface | null;
    timestamps?: boolean;
    replies?: ReplyCommands | null;
    quoted?: QuoteLinks | null;
    repliesBusy?: boolean;
    onResume?: ((resume: Resume) => void) | null;
    onResend?: (() => void) | null;
    onSignIn?: (() => void) | null;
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
    calls,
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
    onSharedMenu,
    onSuggest = null,
    sessionId,
    expansion,
    spot,
    onSpot,
    times = [],
    onTimes = null,
    seekingDay = false,
    onSeekDay = null,
    component,
    bottomInset = 0,
    mods = null,
    timestamps = true,
    replies = null,
    quoted = null,
    repliesBusy = false,
    onResume = null,
    onResend = null,
    onSignIn = null,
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

  const alwaysShown = (item: ChatMessage) => item.query !== null || item.findings !== null;

  const visible = $derived(messages.filter((item) => alwaysShown(item) || modeFor(item.role) !== "off"));

  const backgroundIds = $derived(backgroundTasks.map((task) => task.id));

  provideLiveCalls(() => ({ calls, backgroundIds }));

  const pendingScripts = $derived(visible.filter((item) => item.role === "program" && runningOf(item.toolUseId, calls, backgroundIds)));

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
    const text = selectedText();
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

  const replyTo = (target: string) => {
    const chosen = takeArmed();
    const { id, part } = (chosen && editIn(chosen.range)) ?? { id: target, part: chosen?.text ?? null };
    replies?.reply(id, part);
  };

  provideEditReplies(() => replies?.reply ?? null);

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
      onReply: replies && target ? () => replyTo(target) : null,
      onCapture: () => captureReply(item),
    };
  };

  const lastUserAt = $derived(
    visible.reduce((last, item, index) => (item.role === "user" ? index : last), -1),
  );

  const runningAt = (item: ChatMessage, index: number): Running =>
    item.role === "thinking" || item.role === "working" || item.role === "assistant"
      ? index === visible.length - 1 && streaming && tail === null && !thought(item)
      : runningIn([item], calls, backgroundIds);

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

  const runs = $derived(visibility.steps ? stepRuns(visible) : mods ? foldedRuns(visible) : []);
  const runOf = $derived(new Map(runs.flatMap((run) => run.members.map((id) => [id, run] as const))));

  const activeRun = $derived.by(() => {
    const run = streaming && tail === null ? runs.at(-1) : undefined;
    if (!run) return null;
    const last = visible.findLastIndex((item) => item.id === run.members.at(-1));
    return visible.slice(last + 1).every((item) => item.role === "working" || item.role === "thinking") ? run.id : null;
  });

  const runActive = (run: ToolRun) => run.id === activeRun;

  const runRunning = (run: ToolRun): Running => {
    const running = runningIn(run.rows, calls, backgroundIds);
    return running === WAITING_TURN ? running : runActive(run) || running;
  };

  const rowOpen = (item: ChatMessage) => expansion.isOpen(item.id, startsOpen(item));

  const runOpen = (run: ToolRun) => expansion.isOpen(run.id, run.rows.some((row) => expansion.isOpen(row.id)));

  const groupProps = (run: ToolRun) => ({
    calls: run.calls.map((call) => ({
      tool_use_id: call.toolUseId ?? String(call.id),
      tool: call.toolName ?? "",
      input: call.text,
      isRunning: runningOf(call.toolUseId, calls, backgroundIds) !== false,
      isErrored: call.toolFailed && !call.toolStopped,
      isInterrupted: call.toolStopped === "interrupted",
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
  const server = contextServer();

  const rowOf = (item: ChatMessage) => scroller?.find(`[data-mid="${item.id}"]`) ?? null;

  const bodyOf = (row: HTMLElement) => row.lastElementChild ?? row;

  const turnEnd = (index: number) => {
    const next = visible.findIndex((item, at) => at > index && item.role === "user");
    return next < 0 ? visible.length : next;
  };

  const responseRows = (index: number) => {
    const start = turnStart(index);
    const from = visible[start].role === "user" ? start + 1 : start;
    return visible
      .slice(from, turnEnd(index))
      .map(rowOf)
      .filter((row) => row !== null);
  };

  const replyIdOf = (item: ChatMessage) => (replies && REPLYABLE.includes(item.role) && !item.ephemeral ? item.uuid : null);

  const answeredAt = (index: number): string | null => {
    const after = visible.slice(index, turnEnd(index));
    const before = visible.slice(turnStart(index), index).reverse();
    return [...after, ...before].map(replyIdOf).find((id) => id !== null) ?? null;
  };

  const filesAt = (index: number) => ({
    open: (url: string, filename: string, gallery?: GalleryFile[]) => onSharedLink(url, filename, gallery, answeredAt(index)),
    menu: (url: string, filename: string, at: MenuPoint | null) => onSharedMenu(url, filename, at, answeredAt(index)),
  });

  const fileIn = (rows: HTMLElement[], file: ReplyFile) => {
    const held = rows
      .flatMap((row) => [...row.querySelectorAll<HTMLElement>(SHARED_HOLDER)])
      .find((node) => sameFile(holderUrl(node) ?? "", file, server()));
    return held?.getClientRects().length ? held : (held?.firstElementChild ?? null);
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

  export const showBlock = async (target: number, call: string | null = null) => {
    const id = shownRowOf(target);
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

  const revealEdit = async (target: number, call: string, lines: DiffLine[]) => {
    const edited = quotedRow(messages, call);
    if (edited) expansion.set(edited.id, true);
    await showBlock(target, call);
    await tick();
    const range = editRange(call, lines);
    if (!scroller || !range) return;
    if (!scroller.inView(range)) scroller.bringToTop(range);
    selectRange(range);
  };

  export const reveal = async (target: number, { id: quotedId, part }: ReplyMark) => {
    const edit = editOfPart(part);
    if (edit) return revealEdit(target, quotedId, edit.lines);
    const id = shownRowOf(target);
    await tick();
    const { index, row } = shownRow(id);
    if (!scroller || !row) return;
    const file = fileOfPart(part, server());
    if (file) return scroller.bringToTop(fileIn([row, ...responseRows(index)], file) ?? bodyOf(row));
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
  let headId: number | null = null;
  let shownSession: string | null = untrack(() => sessionId);
  let heldFromEnd: number | null = null;

  provideRowExpansion(rowsOf(() => expansion));

  interface ShownDay {
    day: number;
    at: number;
    id: number;
    index: number;
  }

  const shownDays = $derived.by(() => {
    const shown: ShownDay[] = [];
    if (!timestamps || !settings.showTimestamps) return shown;
    for (const [index, item] of visible.entries()) {
      const run = runOf.get(item.id);
      if (item.timestamp === null || (run && groupHides(run, item.id))) continue;
      const day = dayIndex(item.timestamp);
      const latest = shown.at(-1);
      if (!latest || day > latest.day) shown.push({ day, at: item.timestamp, id: item.id, index });
    }
    return shown;
  });

  const newDays = $derived(new Set(shownDays.map(({ id }) => id)));

  const datesScroll = $derived(settings.showScrollDate && shownDays.length > 0);

  let middle = $state<string | null>(null);

  const viewedDay = $derived.by(() => {
    if (!datesScroll) return null;
    const at = middle === null ? visible.length : visible.findIndex((item) => String(item.id) === middle);
    const viewed = shownDays.findLast(({ index }) => index <= at) ?? null;
    return viewed?.day === dayIndex(Date.now()) ? null : viewed;
  });

  const pickDay = async (at: number) => {
    if (!(await onSeekDay?.(at))) return;
    await tick();
    const target = shownDays.find(({ day }) => day >= dayIndex(at)) ?? visible.at(-1);
    const row = target && shownRow(shownRowOf(target.id)).row;
    if (row) scroller?.bringToTop(row);
  };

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
    untrack(() => {
      if (!follow && spot) scroller?.holdAt(spot);
    });
  });
</script>

{#snippet nothing(_shown: Record<string, unknown>)}{/snippet}

{#snippet scrollDate()}
  {#if viewedDay}
    <ScrollDate
      at={viewedDay.at}
      times={[...times, ...shownDays.map(({ at }) => at)]}
      seeking={seekingDay}
      onTimes={() => onTimes?.()}
      onPick={(at) => void pickDay(at)}
    />
  {/if}
{/snippet}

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
  {const files = $derived(filesAt(index))}
  <MessageItem
    message={item}
    prevRole={visible[index - 1]?.role ?? null}
    nextRole={roleAfter(index)}
    running={runningAt(item, index)}
    gluedTop={separated}
    spaced={spacedAt(index)}
    labelMode={modeFor(item.role) === "label"}
    expanded={rowOpen(item)}
    onToggle={() => expansion.set(item.id, !rowOpen(item))}
    {onAnswer}
    onSharedLink={files.open}
    onSharedMenu={files.menu}
    onSuggest={index > lastUserAt ? onSuggest : null}
    {component}
    {mods}
    {timestamps}
    reply={replyOf(item, index)}
    {quoted}
    onResume={index === resumableAt ? onResume : null}
    {onResend}
    onSignIn={index === resumableAt ? onSignIn : null}
    onQueued={openQueued(item.queued)}
  />
{/snippet}

{#snippet runBlock(run: ToolRun, index: number, separated: boolean)}
  {const files = $derived(filesAt(index))}
  {const before = $derived(visible[index - 1]?.role ?? null)}
  {const last = $derived(visible.findIndex((member) => member.id === run.members.at(-1)))}
  <div
    class="w-full"
    style="padding-top: {separated ? NO_GAP : rowGap(before, 'tool', gapAbove(before, 'tool'), spacedAt(index))}; padding-bottom: {gapBelow(roleAfter(last))}"
  >
    <RunBlock
      {run}
      running={runRunning(run)}
      active={runActive(run)}
      expanded={runOpen(run)}
      onToggle={() => expansion.set(run.id, !runOpen(run))}
      onRowToggle={() => expansion.hold(run.id, runOpen(run))}
      labelMode={(role) => modeFor(role) === "label"}
      onSharedLink={files.open}
      onSharedMenu={files.menu}
    />
  </div>
{/snippet}

<ChatScroller
  bind:this={scroller}
  bind:follow
  asked={pendingAsk(messages)}
  hasContent={visible.length > 0}
  {bottomInset}
  dock
  contentClass={column ? CHAT_COLUMN_CLASS : ""}
  {onSpot}
  onMiddle={datesScroll ? (row) => (middle = row) : null}
  onNearTop={onLoadOlder}
  date={viewedDay ? scrollDate : null}
>
    {#if !visible.length && onEarlier}
      <ChatSeparator {onEarlier} loading={earlierLoading} />
    {/if}
    {@render placedAt(PLACED_START)}
    {#each visible as item, index (item.id)}
      {const run = $derived(runOf.get(item.id))}
      {#if !run || !groupHides(run, item.id)}
        {const dated = $derived(newDays.has(item.id))}
        {const earlier = $derived(index === 0 ? onEarlier : null)}
        {const separated = $derived(dated || earlier !== null)}
        <div
          data-mid={item.id}
          data-reply={replyIdOf(item)}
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
                  {const at = $derived(visible.findIndex((member) => member.id === id))}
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
                  running={runRunning(run)}
                  expanded={!!openGroups[run.id]}
                  onToggle={() => (openGroups[run.id] = !openGroups[run.id])}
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
    {#if waiting}
      {const before = $derived(visible.at(-1)?.role ?? null)}
      <div
        style="padding-top: {rowGap(before, WAITING, gapAbove(before, WAITING), carded(visible.at(-1)))}; padding-bottom: {gapBelow(null)}"
      >
        <WaitingBlock
          scripts={pendingScripts}
          tasks={backgroundTasks}
          onScript={(script) => void showBlock(script.id, script.toolUseId)}
          onSeek={onSeekTask}
          expanded={expansion.isOpen(WAITING)}
          onToggle={() => expansion.toggle(WAITING)}
        />
      </div>
    {:else if status}
      {const before = $derived(visible.at(-1)?.role ?? null)}
      <div
        style="padding-top: {rowGap(before, 'status', gapAbove(before, 'status'), carded(visible.at(-1)))}; padding-bottom: {gapBelow(null)}"
      >
        <StatusProgress kind={status} retry={status === "retrying" ? apiRetry : null} />
      </div>
    {/if}
</ChatScroller>

<svelte:document {onselectionchange} />
