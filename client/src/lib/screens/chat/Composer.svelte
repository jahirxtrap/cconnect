<script lang="ts" module>
  export const REMOVE_CLASS =
    "inline-flex size-4 shrink-0 cursor-pointer items-center justify-center rounded-full text-on-surface-variant transition-colors hover:text-on-surface";
</script>

<script lang="ts">
  import ArrowUp from "@lucide/svelte/icons/arrow-up";
  import Camera from "@lucide/svelte/icons/camera";
  import Images from "@lucide/svelte/icons/images";
  import Mic from "@lucide/svelte/icons/mic";
  import Monitor from "@lucide/svelte/icons/monitor";
  import Paperclip from "@lucide/svelte/icons/paperclip";
  import Plus from "@lucide/svelte/icons/plus";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import SquareDashed from "@lucide/svelte/icons/square-dashed";
  import SquareMousePointer from "@lucide/svelte/icons/square-mouse-pointer";
  import SquareSlash from "@lucide/svelte/icons/square-slash";
  import SquareTerminal from "@lucide/svelte/icons/square-terminal";
  import X from "@lucide/svelte/icons/x";
  import { untrack, type Snippet } from "svelte";
  import type { QueuedMessage } from "$lib/data/chatModels";
  import { formatList } from "$lib/data/format";
  import { fileNameOf } from "$lib/data/paths";
  import { promptLine, SHELL_MARK } from "$lib/data/shellPrompt";
  import {
    SPACE_KEY,
    strokeOf,
    type ModCompletionRow,
    type ModCompletions,
    type ModDecoration,
    type ModFillMode,
    type ModStroke,
  } from "$lib/data/modModels";
  import { fileIcon } from "$lib/ui/fileIcons";
  import { paneFocus } from "$lib/data/paneFocus.svelte";
  import { sessionColorOf } from "$lib/design/sessionColors";
  import { ringVars } from "$lib/design/theme.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { isTouch, systemName } from "$lib/platform";
  import type { LocalFile } from "$lib/platform/deviceFile";
  import { captureScreen, screenCapture } from "$lib/platform/screenCapture.svelte";
  import { startDictation, voiceAvailable } from "$lib/platform/voice";
  import { floatNotice } from "$lib/ui/floatNotice.svelte";
  import { commandIn, commandText, commandToken, takesArguments, type CommandOption } from "$lib/services/capabilitiesApi";
  import type { Customization } from "$lib/services/claudeApi";
  import { OUTLINE_CLASS } from "$lib/ui/Button.svelte";
  import Chip from "$lib/ui/Chip.svelte";
  import ContextMenu from "$lib/ui/ContextMenu.svelte";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import PopupMenu from "$lib/ui/PopupMenu.svelte";
  import ProgressRing from "$lib/ui/ProgressRing.svelte";
  import { hasFiles } from "$lib/ui/fileDrop";
  import { QueuedIcon } from "$lib/ui/icons";
  import { hscrollbar, SCROLL_ROW_CLASS, viewportScrollbar } from "$lib/ui/scrollbar";
  import { ROUND_ACCENT_CLASS, ROUND_BUTTON_CLASS, ROUND_ICON_SIZE } from "$lib/ui/roundButton";
  import StopButton from "$lib/ui/StopButton.svelte";
  import ModDecorations from "$lib/screens/mods/ModDecorations.svelte";
  import ModInline from "$lib/screens/mods/ModInline.svelte";
  import { treeHolds, treeText } from "$lib/screens/mods/modStyle";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import type { Attachment, ComposerElement } from "./state.svelte";
  import { agentMention, agentQuery, atToken } from "./mention";
  import { CHAT_COLUMN_CLASS } from "./paneChrome";
  import { TOOLBAR_GAP_CLASS } from "./toolbarChips";
  import { clipboardFiles } from "$lib/data/pastedFile";
  import { elementLabel } from "$lib/data/pickedElements";
  import { userParts } from "$lib/data/userContent";
  import { keepFocus } from "$lib/ui/keepFocus";
  import { MENU_LIST_CLASS, MENU_SCROLL_CLASS } from "$lib/ui/menuSurface";

  type Agent = Pick<Customization, "name" | "description">;

  interface Props {
    focused: boolean;
    streaming: boolean;
    draft: string;
    onDraft: (value: string) => void;
    attachments: Attachment[];
    elements: ComposerElement[];
    onRemoveElement: (id: number) => void;
    uploading: boolean;
    queue: QueuedMessage[];
    onOpenQueued: (item: QueuedMessage) => void;
    commands: CommandOption[];
    onCommand: (command: CommandOption) => void;
    agents?: Agent[];
    onMention?: (() => void) | null;
    pendingInput: string | null;
    onConsumePending: () => string | null;
    onSend: (text: string) => void;
    history: () => string[];
    onInterrupt: () => void;
    onAttach?: ((files: LocalFile[]) => void) | null;
    onRemoveAttachment: (id: number) => void;
    onOpenAttachment?: ((item: Attachment) => void) | null;
    onCloseSide?: (() => void) | null;
    sessionColor?: string | null;
    blocked?: boolean;
    actionsEnabled?: boolean;
    placeholder?: string;
    ghost?: string | null;
    onKey?: (event: KeyboardEvent, empty: boolean) => boolean;
    onEdit?: (text: string, cursor: number, stroke: ModStroke | null) => void;
    completions?: ModCompletions | null;
    decorations?: ModDecoration[];
    controls?: Snippet;
    band?: Snippet;
    quote?: Snippet | null;
    column?: boolean;
    shellAvailable?: boolean;
    shellLocked?: boolean;
    shellHistory?: string[];
    onShell?: ((command: string) => void) | null;
    mods?: ModSurface | null;
  }

  const {
    focused,
    streaming,
    draft,
    onDraft,
    attachments,
    elements,
    onRemoveElement,
    uploading,
    queue,
    onOpenQueued,
    commands,
    onCommand,
    agents = [],
    onMention = null,
    pendingInput,
    onConsumePending,
    onSend,
    history,
    onInterrupt,
    onAttach = null,
    onRemoveAttachment,
    onOpenAttachment = null,
    onCloseSide = null,
    sessionColor = null,
    blocked = false,
    actionsEnabled = true,
    placeholder = t("TYPE_MESSAGE"),
    ghost = null,
    onKey,
    onEdit,
    completions = null,
    decorations = [],
    column = false,
    controls,
    band,
    quote = null,
    shellAvailable = false,
    shellLocked = false,
    shellHistory = [],
    onShell = null,
    mods = null,
  }: Props = $props();

  const COMMAND_ROW_PROPS = {};

  const commandSite = (command: CommandOption) => `site:command-row:${command.name}`;

  const labelSpells = (command: CommandOption): boolean => {
    const tree = mods?.tree("CommandRow", commandSite(command));
    return !tree || treeHolds(tree, "engine") || treeText(tree).replace(/^\//, "") === command.name;
  };

  let fieldScroll = $state(0);
  let fieldFocused = $state(false);

  const ACTION_CLASS = `${ROUND_BUTTON_CLASS} bg-surface-variant text-on-surface-variant hover:text-on-surface`;
  const FIELD_TEXT = isTouch ? "text-body-lg" : "text-body-md leading-(--chat-line-body)";

  const accent = $derived(sessionColorOf(sessionColor));
  const ring = $derived(accent ? ringVars(accent) : undefined);

  const queueLabel = (item: QueuedMessage) => {
    const { body, elements: picked, paths } = userParts(item);
    return promptLine(body) || formatList([...picked.map(elementLabel), ...paths.map(fileNameOf)]);
  };

  let field = $state<HTMLTextAreaElement | null>(null);

  $effect(() => {
    if (focused) return paneFocus.register("chat", () => field?.focus());
    if (field && document.activeElement === field) field.blur();
  });

  let attachedCount = untrack(() => attachments.length);
  $effect(() => {
    const count = attachments.length;
    if (count > attachedCount && focused && !isTouch) untrack(() => field?.focus());
    attachedCount = count;
  });
  let picker = $state<HTMLInputElement | null>(null);

  const phone = systemName() === "android" || systemName() === "ios";

  const pickFrom = (accept = "", capture = "") => {
    if (!picker) return;
    picker.accept = accept;
    if (capture) picker.setAttribute("capture", capture);
    else picker.removeAttribute("capture");
    picker.click();
  };

  const shoot = async (crop: boolean) => {
    try {
      const shot = await captureScreen(crop);
      if (shot) onAttach?.([shot]);
    } catch {
      floatNotice.tell(t("SCREEN_CAPTURE_FAILED"));
    }
  };

  const shellMode = $derived(shellAvailable && draft.startsWith(SHELL_MARK));
  const shellLine = $derived(draft.slice(SHELL_MARK.length));
  const canSubmit = $derived(
    !blocked &&
      (shellMode ? !shellLocked && !!shellLine.trim() : !!draft.trim() || attachments.length > 0 || elements.length > 0),
  );
  const chipped = $derived(attachments.length > 0 || elements.length > 0);
  const busy = $derived(streaming || uploading);
  const commandsReady = $derived(commands.length > 0);

  let recalled: string[] = [];
  let recalledAt = $state(-1);
  let savedDraft = "";
  let applied = "";

  const leaveHistory = () => {
    recalledAt = -1;
    recalled = [];
  };

  $effect(() => {
    if (recalledAt >= 0 && draft !== applied) leaveHistory();
  });

  const submit = () => {
    if (!canSubmit) return;
    if (shellMode) onShell?.(shellLine);
    else onSend(draft);
    onDraft("");
    leaveHistory();
  };

  const parked = () =>
    !!field &&
    recalledAt >= 0 &&
    field.selectionStart === field.value.length &&
    field.selectionEnd === field.value.length;

  const recallAtEdge = (older: boolean) => {
    if (!field || field.selectionStart !== field.selectionEnd) return;
    const before = field.selectionStart;
    setTimeout(() => {
      if (!field || field.selectionStart !== before || field.selectionEnd !== before) return;
      if (older) recallOlder();
      else recallNewer();
    });
  };

  const recall = (index: number) => {
    const text = index < 0 ? savedDraft : (recalled[index] ?? "");
    recalledAt = index;
    applied = text;
    onDraft(text);
    if (!field) return;
    field.value = text;
    field.setSelectionRange(text.length, text.length);
  };

  const recallOlder = () => {
    if (recalledAt < 0) {
      recalled = history();
      if (!recalled.length) return false;
      savedDraft = draft;
      recall(recalled.length - 1);
      return true;
    }
    if (recalledAt > 0) recall(recalledAt - 1);
    return true;
  };

  const recallNewer = () => {
    if (recalledAt < 0) return false;
    const next = recalledAt + 1;
    recall(next >= recalled.length ? -1 : next);
    return true;
  };

  let sendButton = $state<HTMLButtonElement | null>(null);
  let earlierMenu = $state<ContextMenu<string[]> | null>(null);

  const newestFirst = (earlier: string[]) => earlier.map((text, index) => ({ text, index })).reverse();

  const openEarlier = (event: MouseEvent) => {
    event.preventDefault();
    const earlier = history();
    if (sendButton && earlier.length) earlierMenu?.show(sendButton, earlier);
  };

  const pickEarlier = (earlier: string[], index: number) => {
    if (recalledAt < 0) savedDraft = draft;
    recalled = earlier;
    recall(index);
    focusEnd();
  };

  let dismissed = $state(false);
  let highlighted = $state(0);
  let preview = $state<{ from: string; shown: string } | null>(null);
  let typedAt = $state(0);

  const write = (value: string) => {
    onDraft(value);
    if (field) field.value = value;
  };

  const reopen = () => {
    dismissed = false;
    highlighted = 0;
    preview = null;
  };

  const offer = (value: string, cursor = value.length) => {
    write(value);
    typedAt = cursor;
    reopen();
  };

  export const caret = (): number => field?.selectionStart ?? draft.length;

  export const holdsKeys = (): boolean => !!field && document.activeElement === field;

  export const focusEnd = () => {
    if (!field) return;
    field.focus();
    field.setSelectionRange(field.value.length, field.value.length);
  };

  export const adopt = (text: string, cursor: number) => {
    offer(text, cursor);
    field?.setSelectionRange(cursor, cursor);
  };

  export const place = (text: string, mode: ModFillMode) => {
    const [start, end] =
      mode === "replace"
        ? [0, draft.length]
        : mode === "append"
          ? [draft.length, draft.length]
          : [field?.selectionStart ?? draft.length, field?.selectionEnd ?? draft.length];
    offer(`${draft.slice(0, start)}${text}${draft.slice(end)}`, start + text.length);
    field?.focus();
    field?.setSelectionRange(start + text.length, start + text.length);
  };

  const acceptGhost = () => {
    if (!ghost) return;
    offer(ghost);
    field?.focus();
  };

  const openCommands = () => {
    if (!draft.trimStart().startsWith("/")) write("/");
    reopen();
    field?.focus();
  };

  const openShell = () => {
    if (!draft.startsWith(SHELL_MARK)) write(SHELL_MARK);
    reopen();
    field?.focus();
  };

  let actionsOpen = $state(false);
  let listening = $state(false);
  let heard = $state("");
  let stopDictation: (() => void) | null = null;

  const joined = (base: string, addition: string) =>
    base && !base.endsWith(" ") ? `${base} ${addition}` : `${base}${addition}`;

  const toggleVoice = () => {
    if (listening) {
      stopDictation?.();
      return;
    }
    listening = true;
    heard = "";
    stopDictation = startDictation({
      onPartial: (text) => (heard = text),
      onFinal: (text) => {
        if (text) write(joined(draft, text));
        heard = "";
      },
      onEnd: () => {
        listening = false;
        heard = "";
        stopDictation = null;
      },
    });
  };

  type Matchable = Pick<CommandOption, "name" | "aliases">;

  const matchedAlias = (command: Matchable, token: string) => {
    if (command.name.toLowerCase().includes(token)) return null;
    const aliases = command.aliases.filter((alias) => alias.toLowerCase().includes(token));
    return aliases.find((alias) => alias.toLowerCase().startsWith(token)) ?? aliases[0] ?? null;
  };

  const matchRank = (command: Matchable, token: string) => {
    const name = command.name.toLowerCase();
    if (name.startsWith(token)) return 0;
    const alias = matchedAlias(command, token)?.toLowerCase();
    if (alias?.startsWith(token)) return 1;
    if (name.includes(token)) return 2;
    return alias ? 3 : null;
  };

  const query = $derived(preview && draft === preview.shown ? preview.from : draft);

  const typed = $derived(dismissed ? null : commandToken(query));

  const argumentFor = $derived.by(() => {
    if (dismissed || typed !== null) return null;
    const command = commandIn(commands, query);
    return command?.argumentHint ? command : null;
  });

  const suggestions = $derived.by(() => {
    if (!commandsReady) return [];
    if (argumentFor) return [argumentFor];
    if (typed === null) return [];
    const token = typed.toLowerCase();
    return commands
      .map((command) => ({ command, rank: matchRank(command, token) }))
      .filter((match): match is { command: CommandOption; rank: number } => match.rank !== null)
      .sort((left, right) => left.rank - right.rank)
      .map(({ command }) => command);
  });

  const shellRank = (entry: string, token: string) => {
    const lower = entry.toLowerCase();
    if (lower === token) return -1;
    if (lower.startsWith(token)) return 0;
    return lower.includes(token) ? 2 : null;
  };

  const typedShell = $derived(
    dismissed || !shellAvailable || !query.startsWith(SHELL_MARK) || query.includes("\n")
      ? null
      : query.slice(SHELL_MARK.length).trimStart(),
  );

  const shellSuggestions = $derived.by(() => {
    if (typedShell === null) return [];
    const token = typedShell.toLowerCase();
    return shellHistory
      .map((command) => ({ command, rank: shellRank(command, token) }))
      .filter((match): match is { command: string; rank: number } => match.rank !== null)
      .sort((left, right) => left.rank - right.rank)
      .map(({ command }) => command);
  });

  const mention = $derived(dismissed || typed !== null ? null : atToken(query, typedAt));
  const mentionStart = $derived(mention?.start ?? null);

  $effect(() => {
    if (mentionStart !== null) onMention?.();
  });

  type RowEntry = { command: null; row: ModCompletionRow; span: { start: number; end: number }; shell: null };
  type Entry = { command: CommandOption; row: null; shell: null } | RowEntry | { command: null; row: null; shell: string };

  const agentEntries = $derived.by<RowEntry[]>(() => {
    if (mention === null) return [];
    const token = agentQuery(mention.typed);
    const span = { start: mention.start, end: typedAt };
    const spaced = /^\s/.test(query.slice(typedAt));
    return agents
      .map((agent) => ({ agent, rank: matchRank({ name: agent.name, aliases: [] }, token) }))
      .filter((match): match is { agent: Agent; rank: number } => match.rank !== null)
      .sort((left, right) => left.rank - right.rank)
      .map(({ agent }) => ({
        command: null,
        row: {
          text: spaced ? agentMention(agent.name).trimEnd() : agentMention(agent.name),
          label: `@${agent.name}`,
          description: agent.description ?? "",
        },
        span,
        shell: null,
      }));
  });
  const modEntries = $derived<RowEntry[]>(
    dismissed || !completions
      ? []
      : completions.rows.map((row) => ({
          command: null,
          row,
          span: { start: completions.start, end: completions.end },
          shell: null,
        })),
  );
  const rowEntries = $derived<RowEntry[]>([...agentEntries, ...modEntries]);
  const entries = $derived<Entry[]>([
    ...suggestions.map((command) => ({ command, row: null, shell: null })),
    ...shellSuggestions.map((shell) => ({ command: null, row: null, shell })),
    ...rowEntries,
  ]);
  const pickable = $derived<Entry[]>(argumentFor ? rowEntries : entries);
  const active = $derived(pickable.length ? highlighted % pickable.length : 0);
  const current = $derived(pickable[active] ?? null);

  const taken = (entry: RowEntry): string =>
    `${query.slice(0, entry.span.start)}${entry.row.text}${query.slice(entry.span.end)}`;

  const caretAfter = (entry: RowEntry) => {
    const at = entry.span.start + entry.row.text.length;
    field?.setSelectionRange(at, at);
  };

  const take = (entry: RowEntry) => {
    const text = taken(entry);
    preview = null;
    write(text);
    dismissed = true;
    field?.focus();
    caretAfter(entry);
  };

  let stroke: ModStroke | null = null;

  const typedStroke = (event: InputEvent): ModStroke | null =>
    event.inputType === "insertText" && event.data?.length === 1
      ? { key: event.data === " " ? SPACE_KEY : event.data }
      : null;

  const oninput = (event: Event) => {
    const target = event.currentTarget as HTMLTextAreaElement;
    const input = event as InputEvent;
    onDraft(target.value);
    typedAt = target.selectionStart;
    onEdit?.(
      target.value,
      target.selectionStart,
      input.inputType?.startsWith("insertFrom") ? null : (stroke ?? typedStroke(input)),
    );
    stroke = null;
    reopen();
  };

  const entryText = (entry: Entry): string =>
    entry.command ? commandText(entry.command) : entry.shell !== null ? `${SHELL_MARK}${entry.shell}` : taken(entry);

  const cycle = (step: number, keepFirst = false) => {
    if (!pickable.length) return;
    highlighted = !keepFirst || preview ? (active + step + pickable.length) % pickable.length : active;
    const entry = pickable[highlighted];
    const text = entryText(entry);
    preview = { from: query, shown: text };
    write(text);
    if (entry.row) caretAfter(entry);
  };

  const complete = (command: CommandOption) => {
    preview = null;
    write(takesArguments(command) ? commandText(command) : "");
    field?.focus();
    if (!takesArguments(command)) onCommand(command);
  };

  const runShell = (command: string) => {
    preview = null;
    field?.focus();
    if (shellLocked) {
      write(`${SHELL_MARK}${command}`);
      return;
    }
    write("");
    onShell?.(command);
  };

  const choose = (entry: Entry) =>
    entry.command ? complete(entry.command) : entry.shell !== null ? runShell(entry.shell) : take(entry);

  const pick = (event: Event) => {
    const input = event.currentTarget as HTMLInputElement;
    onAttach?.(Array.from(input.files ?? []));
    input.value = "";
  };

  $effect(() => {
    if (pendingInput === null) return;
    const restored = onConsumePending();
    if (restored === null) return;
    offer(restored);
    field?.focus();
  });

  const insertNewline = () => {
    if (!field) return;
    const { selectionStart, selectionEnd, value } = field;
    const updated = `${value.slice(0, selectionStart)}\n${value.slice(selectionEnd)}`;
    onDraft(updated);
    field.value = updated;
    field.selectionStart = selectionStart + 1;
    field.selectionEnd = selectionStart + 1;
  };

  const onkeydown = (event: KeyboardEvent) => {
    if (event.isComposing) return;
    stroke = strokeOf(event);
    if (onKey?.(event, !draft)) {
      event.preventDefault();
      return;
    }
    if (event.key === "Tab" && !draft && ghost) {
      event.preventDefault();
      acceptGhost();
      return;
    }
    if (current) {
      if (event.key === "Tab") {
        event.preventDefault();
        cycle(event.shiftKey ? -1 : 1, true);
        return;
      }
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        cycle(event.key === "ArrowDown" ? 1 : -1);
        return;
      }
      if (event.key === "Enter" && !isTouch && !event.shiftKey) {
        event.preventDefault();
        choose(current);
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        dismissed = true;
        return;
      }
    }
    if (event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) return;
    if ((event.key === "ArrowUp" || event.key === "ArrowDown") && !event.shiftKey && !event.ctrlKey && !event.metaKey) {
      const older = event.key === "ArrowUp";
      if (!parked()) {
        recallAtEdge(older);
        return;
      }
      event.preventDefault();
      if (older) recallOlder();
      else recallNewer();
      return;
    }
    if (event.key !== "Enter" || isTouch) return;
    event.preventDefault();
    if (event.shiftKey || event.ctrlKey || event.metaKey) insertNewline();
    else submit();
  };

  let pressed: EventTarget | null = null;

  const focusField = (event: MouseEvent) => {
    if (event.target !== pressed || (event.target as HTMLElement).closest("button, a, input, textarea")) return;
    focusEnd();
  };

  const ondragenter = (event: DragEvent) => {
    if (!hasFiles(event)) field?.focus();
  };

  const onpaste = (event: ClipboardEvent) => {
    const files = clipboardFiles(event.clipboardData);
    if (!files.length || !onAttach) return;
    event.preventDefault();
    onAttach(files);
  };
</script>

{#snippet removal(onremove: () => void)}
  <button
    type="button"
    {@attach keepFocus}
    onclick={onremove}
    aria-label={t("DELETE")}
    class={REMOVE_CLASS}
  >
    <X size={14} />
  </button>
{/snippet}

{#snippet entryList()}
  {#if entries.length && fieldFocused}
    <div {@attach keepFocus} class="absolute inset-x-0 bottom-full z-40 mb-1.5 max-h-64 {MENU_LIST_CLASS}">
      <div class={MENU_SCROLL_CLASS} {@attach viewportScrollbar}>
        {#each entries as entry (entry.command ? `/${entry.command.name}` : entry.row ? `+${entry.row.text}` : `${SHELL_MARK}${entry.shell}`)}
          <button
            type="button"
            {@attach keepFocus}
            onclick={() => choose(entry)}
            onmouseenter={() => {
              const at = pickable.indexOf(entry);
              if (at >= 0) highlighted = at;
            }}
            class="ripple flex w-full min-w-0 cursor-pointer flex-col items-start rounded-md px-2.5 py-1.5 text-left {entry === current
              ? 'bg-hover'
              : ''}"
          >
            {#if entry.command}
              {const command = $derived(entry.command)}
              {const alias = $derived(typed === null ? null : matchedAlias(command, typed.toLowerCase()))}
              {#snippet commandName(_shown: Record<string, unknown>)}
                <span class={command.argumentHint ? "text-on-surface" : ""}>/{command.name}</span>
              {/snippet}
              {#if mods?.state.surface}
                {const drawn = $derived(!!mods.tree("CommandRow", commandSite(command)))}
                <span class="flex w-full min-w-0 items-center gap-1.5 text-body-md {command.argumentHint ? 'text-on-surface-variant' : ''}">
                  <ModInline {mods} component="CommandRow" instanceId={commandSite(command)} props={COMMAND_ROW_PROPS} engine={commandName} eager class="max-w-full shrink-0" />
                  <span class="min-w-0 truncate"
                    >{#if !labelSpells(command)}<span class="text-on-surface-variant">/{command.name}</span>{/if}{#if alias}<span
                        class="text-on-surface-variant">&nbsp;({alias})</span
                      >{/if}{#if command.argumentHint}&nbsp;{command.argumentHint}{/if}</span
                  >
                  {#if drawn}
                    <Puzzle class="ml-auto size-3.5 shrink-0 text-on-surface-variant" aria-label={t("MOD")} />
                  {/if}
                </span>
              {:else}
                <span class="w-full truncate text-body-md {command.argumentHint ? 'text-on-surface-variant' : ''}">
                  {@render commandName({})}{#if alias}<span class="text-on-surface-variant">&nbsp;({alias})</span
                    >{/if}{#if command.argumentHint}&nbsp;{command.argumentHint}{/if}
                </span>
              {/if}
              {#if command.description}
                <span class="w-full truncate text-body-sm text-on-surface-variant">{command.description}</span>
              {/if}
            {:else if entry.row}
              <span class="w-full truncate text-body-md">{entry.row.label}</span>
              {#if entry.row.description}
                <span class="w-full truncate text-body-sm text-on-surface-variant">{entry.row.description}</span>
              {/if}
            {:else}
              <span class="w-full truncate font-mono text-body-md">{entry.shell}</span>
            {/if}
          </button>
        {/each}
      </div>
    </div>
  {/if}
{/snippet}

<div class="relative shrink-0 px-(--page-inset) pt-2.5 pb-4 in-data-[layout=mobile]:pb-3 in-data-companion:pb-3 {column ? CHAT_COLUMN_CLASS : ''}">
  {@render band?.()}
  <div
    style={ring}
    class="relative rounded-dock bg-surface shadow-composer {ring
      ? ''
      : '[--c-accent-ring:var(--c-outline-variant)]'}"
  >
    <!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events -->
    <div onpointerdowncapture={(event) => (pressed = event.target)} onclick={focusField} class="relative flow-root cursor-text">
      {@render entryList()}
      {#if queue.length}
        <div
          {@attach hscrollbar({ wheel: true })}
          class="{SCROLL_ROW_CLASS} mx-3.5 mt-3 flex gap-1.5"
        >
          {#each queue as item (item.id)}
            <Chip name={queueLabel(item)} icon={QueuedIcon} onclick={() => onOpenQueued(item)} trailing={item.upload ? uploadRing : undefined} />
            {#snippet uploadRing()}
              <ProgressRing value={item.upload?.progress ?? 1} size={16} stroke={2} />
            {/snippet}
          {/each}
        </div>
      {/if}

      {#if quote}
        <div class="mx-2 {queue.length ? 'mt-1.5' : 'mt-2'}">{@render quote()}</div>
      {/if}

      {#if chipped}
        <div
          {@attach hscrollbar({ wheel: true })}
          class="{SCROLL_ROW_CLASS} mx-3.5 flex gap-1.5 {queue.length || quote ? 'mt-1.5' : 'mt-3'}"
        >
          {#each elements as item (item.id)}
            <Chip name={elementLabel(item)} icon={SquareMousePointer}>
              {#snippet trailing()}
                {@render removal(() => onRemoveElement(item.id))}
              {/snippet}
            </Chip>
          {/each}
          {#each attachments as item (item.id)}
            <Chip
              name={item.name}
              file
              icon={fileIcon(item.name)}
              onclick={onOpenAttachment ? () => onOpenAttachment(item) : undefined}
            >
              {#snippet trailing()}
                {@render removal(() => onRemoveAttachment(item.id))}
              {/snippet}
            </Chip>
          {/each}
        </div>
      {/if}

      <div class="relative px-3.5 pb-1.5 {queue.length || chipped || quote ? 'pt-1.5' : 'pt-3'}">
        {#if ghost && !draft && !listening}
          <button
            type="button"
            {@attach keepFocus}
            onclick={acceptGhost}
            class="absolute right-3.5 bottom-1.5 z-10 cursor-pointer rounded-sm px-1.5 text-caption text-on-surface-variant {OUTLINE_CLASS} transition-colors hover:bg-hover"
          >
            {isTouch ? t("ACCEPT") : "Tab"}
          </button>
        {/if}
        <div class="relative">
          {#if decorations.length}
            <ModDecorations text={draft} {decorations} scrollTop={fieldScroll} class={FIELD_TEXT} />
          {/if}
          <textarea
            bind:this={field}
            value={draft}
            {oninput}
            {onkeydown}
            {onpaste}
            {ondragenter}
            onfocus={() => {
              fieldFocused = true;
              if (dismissed) reopen();
            }}
            onpointerdown={() => {
              if (dismissed) reopen();
            }}
            onblur={() => (fieldFocused = false)}
            onscroll={(event) => (fieldScroll = event.currentTarget.scrollTop)}
            rows="1"
            placeholder={listening ? t("VOICE_LISTENING") : (ghost ?? placeholder)}
            class="field-auto no-scrollbar relative block max-h-36 w-full resize-none bg-transparent caret-accent outline-none placeholder:text-faint {FIELD_TEXT} {shellMode
              ? 'font-mono'
              : ''} {ghost &&
            !draft &&
            !listening
              ? 'pr-16'
              : ''} {decorations.length ? 'text-transparent' : ''}"
          ></textarea>
        </div>
        {#if heard}
          <p class="pt-1 text-body-md wrap-anywhere text-on-surface-variant">{heard}</p>
        {/if}
      </div>

      <div class="flex items-center {TOOLBAR_GAP_CLASS} px-2 pt-1.5 pb-2">
        {#if onCloseSide}
          <button
            type="button"
            {@attach keepFocus}
            onclick={onCloseSide}
            aria-label={t("CLOSE")}
            title={t("CLOSE")}
            class={ACTION_CLASS}
          >
            <X size={ROUND_ICON_SIZE} />
          </button>
        {:else if !actionsEnabled}
          <button
            type="button"
            disabled
            aria-label={t("ACTIONS")}
            title={t("ACTIONS")}
            class="{ROUND_BUTTON_CLASS} bg-surface-variant text-faint disabled:cursor-default"
          >
            <Plus size={ROUND_ICON_SIZE} />
          </button>
        {:else}
          <PopupMenu
            open={actionsOpen}
            side="top"
            label={t("ACTIONS")}
            triggerClass="shrink-0"
            onOpenChange={(open) => (actionsOpen = open)}
          >
            {#snippet trigger()}
              <span title={t("ACTIONS")} class={ACTION_CLASS}>
                <Plus size={ROUND_ICON_SIZE} />
              </span>
            {/snippet}
            {#if phone}
              <MenuItem
                icon={Camera}
                text={t("ATTACH_CAMERA")}
                onclick={() => pickFrom("image/*", "environment")}
              />
              <MenuItem icon={Images} text={t("ATTACH_GALLERY")} onclick={() => pickFrom("image/*,video/*")} />
            {/if}
            <MenuItem icon={Paperclip} text={t("ATTACH_FILES")} onclick={() => pickFrom()} />
            {#if screenCapture}
              <MenuItem icon={SquareDashed} text={t("SCREEN_CROP")} onclick={() => void shoot(true)} />
              <MenuItem icon={Monitor} text={t("SCREEN_CAPTURE")} onclick={() => void shoot(false)} />
            {/if}
            {#if commandsReady}
              <MenuItem icon={SquareSlash} text={t("COMMANDS")} onclick={openCommands} />
            {/if}
            {#if shellAvailable}
              <MenuItem icon={SquareTerminal} text={t("SHELL_COMMAND")} onclick={openShell} />
            {/if}
          </PopupMenu>
        {/if}

        {#if controls}
          {@render controls()}
        {:else}
          <div class="flex-1"></div>
        {/if}

        {#if voiceAvailable()}
          <button
            type="button"
            {@attach keepFocus}
            onclick={toggleVoice}
            aria-label={t(listening ? "VOICE_STOP" : "VOICE_START")}
            title={t(listening ? "VOICE_STOP" : "VOICE_START")}
            class={listening ? ROUND_ACCENT_CLASS : ACTION_CLASS}
          >
            <Mic size={ROUND_ICON_SIZE} />
          </button>
        {/if}
        {#if busy}
          <StopButton onclick={onInterrupt} />
        {/if}
        <button
          bind:this={sendButton}
          type="button"
          aria-disabled={!canSubmit}
          {@attach keepFocus}
          onclick={submit}
          oncontextmenu={openEarlier}
          aria-label={t("SEND")}
          title={t("SEND")}
          class="{ROUND_BUTTON_CLASS} {canSubmit
            ? 'bg-accent text-on-accent'
            : 'bg-surface-variant text-faint'} aria-disabled:cursor-default"
        >
          <ArrowUp size={ROUND_ICON_SIZE} />
        </button>
        <ContextMenu bind:this={earlierMenu} side="top" align="end">
          {#snippet children(earlier: string[])}
            {#each newestFirst(earlier) as entry (entry.index)}
              <MenuItem text={entry.text} onclick={() => pickEarlier(earlier, entry.index)} />
            {/each}
          {/snippet}
        </ContextMenu>
      </div>
    </div>
  </div>

  <input bind:this={picker} type="file" multiple onchange={pick} class="hidden" />
</div>
