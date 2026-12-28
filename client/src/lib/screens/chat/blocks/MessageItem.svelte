<script lang="ts">
  import Bell from "@lucide/svelte/icons/bell";
  import Bot from "@lucide/svelte/icons/bot";
  import Inbox from "@lucide/svelte/icons/inbox";
  import Info from "@lucide/svelte/icons/info";
  import Lightbulb from "@lucide/svelte/icons/lightbulb";
  import LogIn from "@lucide/svelte/icons/log-in";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import SquareMousePointer from "@lucide/svelte/icons/square-mouse-pointer";
  import TriangleAlert from "@lucide/svelte/icons/triangle-alert";
  import type { Snippet } from "svelte";
  import type { ChatMessage, GalleryFile, InteractionData, Resume, Role } from "$lib/data/chatModels";
  import { formatDuration, formatTokens, joined } from "$lib/data/format";
  import { gridHeight } from "$lib/ui/gridHeight";
  import { QueuedIcon, type IconSource } from "$lib/ui/icons";
  import ProgressRing from "$lib/ui/ProgressRing.svelte";
  import ContextMenu from "$lib/ui/ContextMenu.svelte";
  import { menuPointOf, type SharedMenuHandler } from "$lib/ui/menuSurface";
  import MenuItem from "$lib/ui/MenuItem.svelte";
  import { copyText } from "$lib/platform/clipboard";
  import { speech } from "$lib/platform/speech.svelte";
  import { settings } from "$lib/data/settings.svelte";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { formatClock } from "$lib/data/time";
  import { usageErrorText } from "$lib/data/usageWindows";
  import { fileNameOf } from "$lib/data/paths";
  import { receiverName } from "$lib/data/sentMessage";
  import { sharedPathIn, userContent } from "$lib/data/userContent";
  import { elementLabel } from "$lib/data/pickedElements";
  import { shellRunOf } from "$lib/data/shellPrompt";
  import type { SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { inOneLine } from "$lib/markdown/render";
  import { agentFieldsOf, diffLinesOf } from "$lib/services/chatSocket";
  import { contextFileLinks, contextServer } from "$lib/services/serverContext";
  import { downloadUrl } from "$lib/services/sharedApi";
  import Chip from "$lib/ui/Chip.svelte";
  import ModInline from "$lib/screens/mods/ModInline.svelte";
  import { CLAUDE_ICONS } from "$lib/screens/claude/ClaudeDetail.svelte";
  import UsageWindows from "$lib/screens/claude/UsageWindows.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import type { ModSurface } from "$lib/screens/mods/modSurface.svelte";
  import CodeBlock from "$lib/ui/CodeBlock.svelte";
  import { joinedCorners } from "$lib/ui/joinedCorners";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import PlainText from "$lib/ui/PlainText.svelte";
  import { hscrollbar, SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import AgentBlock from "./AgentBlock.svelte";
  import { MENU_SPEECH, MENU_TEXT_ACTIONS, TEXT_ACTION_ICONS } from "$lib/ui/textActions";
  import type { Running } from "../activityLook";
  import { callSummary, workingLabel } from "../toolRuns";
  import NestedRows from "./NestedRows.svelte";
  import ProgramBlock from "./ProgramBlock.svelte";
  import Collapsible from "./Collapsible.svelte";
  import CompactBlock from "./CompactBlock.svelte";
  import GeneratedMedia from "./GeneratedMedia.svelte";
  import SharedBlock from "./SharedBlock.svelte";
  import FileChangeBlock from "./FileChangeBlock.svelte";
  import FileChips from "./FileChips.svelte";
  import FindingsBlock from "./FindingsBlock.svelte";
  import InteractionBlock from "./InteractionBlock.svelte";
  import NoticeCard from "./NoticeCard.svelte";
  import PeerMessageBlock from "./PeerMessageBlock.svelte";
  import PlanBlock from "./PlanBlock.svelte";
  import QueryBlock from "./QueryBlock.svelte";
  import ReplyActions, { type ReplyHandlers } from "./ReplyActions.svelte";
  import ReplyQuote, { type QuoteLinks } from "./ReplyQuote.svelte";
  import SessionFacts from "./SessionFacts.svelte";
  import ShellOutput from "./ShellOutput.svelte";
  import ToolBlock from "./ToolBlock.svelte";
  import { gapAbove, gapBelow, NO_GAP, rowGap, type GapRole } from "./gaps";
  import { callStatusOf, HEAD_BUTTON_CLASS } from "./headTones";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { toolIcon } from "$lib/ui/toolIcons";
  import { RESUME_LOOK } from "./resume";
  import { rowSite } from "./rowSite";
  import { TINT_CLASS } from "./tint";
  import { timingsShown } from "./timings";
  import UserText from "./UserText.svelte";
  import WorkflowBlock from "./WorkflowBlock.svelte";

  interface Props {
    message: ChatMessage;
    prevRole: Role | null;
    nextRole: GapRole | null;
    running: Running;
    gluedTop?: boolean;
    spaced?: boolean;
    nested?: boolean;
    labelMode?: boolean;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onGrow?: (grow: () => void, anchor: HTMLElement | null) => void;
    onAnswer?: (requestId: string, optionId: string) => void;
    onSharedLink?: (url: string, filename: string, gallery?: GalleryFile[]) => void;
    onSharedMenu?: SharedMenuHandler | null;
    onSuggest?: SuggestionPicker | null;
    component?: Snippet<[InteractionData, (grow: () => void, anchor: HTMLElement | null) => void]>;
    mods?: ModSurface | null;
    timestamps?: boolean;
    reply?: ReplyHandlers | null;
    quoted?: QuoteLinks | null;
    onResume?: ((resume: Resume) => void) | null;
    onSignIn?: (() => void) | null;
    onQueued?: (() => void) | null;
  }

  const SPINNER_ID = "spinner";

  const {
    message,
    prevRole,
    nextRole,
    running,
    gluedTop = false,
    spaced = false,
    nested = false,
    labelMode = false,
    expanded = null,
    onToggle = null,
    onGrow = (grow) => grow(),
    onAnswer,
    onSharedLink,
    onSharedMenu = null,
    onSuggest = null,
    component,
    mods = null,
    timestamps = true,
    reply = null,
    quoted = null,
    onResume = null,
    onSignIn = null,
    onQueued = null,
  }: Props = $props();

  const resume = $derived(
    onResume ? (message.role === "interrupted" ? "continue" : message.role === "api_error" ? message.resume : null) : null,
  );

  const server = contextServer();
  const fileLink = contextFileLinks();
  const timings = timingsShown();

  const fileAt = (path: string): string | null => {
    const shared = sharedPathIn(path);
    return shared === null ? fileLink(path) : downloadUrl(shared, server());
  };

  const rowId = $derived(String(message.id));
  const status = $derived(callStatusOf(message));
  const spinnerProps = $derived({ word: t("WORKING"), message: null, suffix: "", mode: running ? "requesting" : "responding" });
  const gap = $derived(gapAbove(prevRole, message.role));
  const top = $derived(
    gluedTop || (nested && prevRole === null) ? NO_GAP : rowGap(prevRole, message.role, gap, spaced),
  );
  const bottom = $derived(nested ? NO_GAP : gapBelow(nextRole));

  let bubbleMenu = $state<ContextMenu<string> | null>(null);

  const openBubbleMenu = (event: MouseEvent) => {
    const at = menuPointOf(event);
    if (event.defaultPrevented || !at || !quoted?.reply || !message.uuid || !document.getSelection()?.isCollapsed) return;
    event.preventDefault();
    const spoken = (event.currentTarget as HTMLElement).closest<HTMLElement>("[data-speech]")?.dataset.speech;
    bubbleMenu?.show(at, spoken ?? MENU_SPEECH);
  };
</script>

{#snippet rowButton(label: string, Icon: IconSource, color: string, onclick: () => void)}
  <span class="-mr-1.25 flex shrink-0 self-center {color}">
    <TooltipIconButton {label} inheritColor class={HEAD_BUTTON_CLASS} {onclick}>
      <Icon />
    </TooltipIconButton>
  </span>
{/snippet}

{#snippet resumeButton(color: string)}
  {#if onSignIn && message.role === "api_error"}
    {@render rowButton(t("ACCOUNT_RELOGIN"), LogIn, color, onSignIn)}
  {:else if resume && onResume}
    {const kind = $derived(resume)}
    {@render rowButton(t(RESUME_LOOK[kind].label), RESUME_LOOK[kind].icon, color, () => onResume(kind))}
  {/if}
{/snippet}

{#snippet working(props: Record<string, unknown>)}
  <Collapsible
    label={`${typeof props.message === "string" && props.message ? props.message : typeof props.word === "string" ? props.word : t("WORKING")}${typeof props.suffix === "string" ? props.suffix : ""}`}
    icon={Bot}
    preview={(running && workingLabel(message.workingStep)) || callSummary(message.children, timings())}
    labelOnly={!message.children.length}
    {running}
    {expanded}
    {onToggle}
    tone="quiet"
  >
    <NestedRows rows={message.children} active={running} {onSharedLink} {onSharedMenu} />
  </Collapsible>
{/snippet}

{#snippet userRow(props: Record<string, unknown>)}
  {const content = $derived(userContent(message, server()))}
  {const body = $derived(typeof props.text === "string" ? props.text : content.body)}
  {const shell = $derived(message.shell ?? shellRunOf(body))}
  {const showTime = $derived(timestamps && message.timestamp !== null && settings.showTimestamps)}
  {const chips = $derived(content.attachments.length + content.elements.length)}
  {const [first] = $derived(content.said)}
  {const said = $derived(body === content.body ? content.said : [{ ...first, body, runs: [{ kind: "text" as const, text: body }] }])}
  {const corners = $derived(joinedCorners(prevRole === "user", nextRole === "user", "panel"))}
  <div class="w-full px-(--page-inset)">
    <div
      role="presentation"
      data-bubble
      oncontextmenu={openBubbleMenu}
      class="flex w-full min-w-0 flex-col {corners} bg-surface-variant px-3 py-(--chat-pad-md) {chips || shell || said.some((part) => part.reply)
        ? 'chat-gap'
        : ''}"
    >
      {#each said as part, index (index)}
        {#if part.reply}
          {const mark = $derived(part.reply)}
          {const target = $derived(mark.id)}
          <ReplyQuote
            reply={mark}
            excerpt={message.replies[target] ?? quoted?.excerpt(target) ?? null}
            seeking={quoted?.seeking === target}
            onSeek={quoted ? () => quoted.seek(mark) : null}
            onView={quoted ? () => quoted.view(mark) : null}
            class="bg-hover"
          />
        {/if}
        {#if part.body && !shell}
          <p data-reply-text class="text-body-md leading-(--chat-line-body) wrap-anywhere whitespace-pre-wrap">
            <UserText runs={part.runs} onOpen={onSharedLink} onMenu={onSharedMenu} />
          </p>
        {/if}
      {/each}
      {#if shell}
        <ShellOutput run={shell} />
      {/if}
      {#if chips || showTime || message.sendStatus === "error" || message.queued}
        <div class="flex w-full items-end">
          {#if chips}
            <div {@attach hscrollbar()} class="{SCROLL_ROW_CLASS} flex min-w-0 flex-1 gap-1.5">
              {#each content.elements as element, index (index)}
                <Chip name={elementLabel(element)} icon={SquareMousePointer} />
              {/each}
              <FileChips files={content.attachments} {onSharedLink} {onSharedMenu} />
            </div>
          {:else}
            <div class="flex-1"></div>
          {/if}
          {#if showTime}
            <span class="pl-2 text-caption text-faint select-none">
              {formatClock(message.timestamp ?? 0)}
            </span>
          {/if}
          {#if message.sendStatus === "error"}
            <TriangleAlert size={14} class="ml-1.5 shrink-0 text-error" />
          {/if}
          {#if message.queued}
            <span class="-my-1.5 -mr-1.5 ml-0.5 flex shrink-0 text-faint">
              <TooltipIconButton label={t("QUEUED_MESSAGE")} inheritColor enabled={!!onQueued} class="size-7" onclick={() => onQueued?.()}>
                {#if message.upload}
                  <ProgressRing value={message.upload.progress} />
                {:else}
                  <QueuedIcon />
                {/if}
              </TooltipIconButton>
            </span>
          {/if}
        </div>
      {/if}
    </div>
  </div>
  {#if quoted?.reply && message.uuid}
    {const reply = $derived(quoted.reply)}
    {const target = $derived(message.uuid)}
    <ContextMenu bind:this={bubbleMenu}>
      {#snippet children(speechKey: string)}
        {const spoken = $derived(shell?.command ?? body)}
        {#each MENU_TEXT_ACTIONS as action (action)}
          {const icon = $derived(TEXT_ACTION_ICONS[action])}
          {#if action === "reply"}
            <MenuItem {icon} text={t("REPLY")} onclick={() => reply(target)} />
          {:else if action === "speak" && speech.available}
            <MenuItem {icon} text={t("SPEECH_LISTEN")} onclick={() => speech.speakText(speechKey, spoken)} />
          {:else if action === "copy"}
            <MenuItem {icon} text={t("COPY")} onclick={() => void copyText(spoken)} />
          {/if}
        {/each}
      {/snippet}
    </ContextMenu>
  {/if}
{/snippet}

{#snippet assistantRow(props: Record<string, unknown>)}
  <div data-reply-text class="w-full px-(--page-inset)">
    <MarkdownText
      text={typeof props.text === "string" ? props.text : message.text}
      class="markdown-chat"
      {onSharedLink}
      {onSharedMenu}
      {onSuggest}
    />
  </div>
{/snippet}

{#snippet sentFiles()}
  <FileChips files={(message.sent?.files ?? []).map((path) => ({ name: fileNameOf(path), url: fileAt(path) }))} {onSharedLink} {onSharedMenu} />
{/snippet}

{#snippet receivedFiles()}
  <FileChips files={userContent(message, server()).attachments} {onSharedLink} {onSharedMenu} />
{/snippet}

{#snippet toolRow(props: Record<string, unknown>)}
  {#if message.query}
    <QueryBlock
      query={message.query}
      statements={message.statements}
      result={typeof props.output === "string" ? props.output : message.result}
      {status}
      {running}
      {expanded}
      {onToggle}
    />
  {:else if message.findings}
    <FindingsBlock
      name={message.toolName ?? t("TOOLS")}
      call={message.toolUseId}
      findings={message.findings}
      {status}
      {running}
      {expanded}
      {onToggle}
    />
  {:else if message.sent}
    <PeerMessageBlock
      name={receiverName(message.sent, message.toolName ?? t("TOOLS"))}
      icon={toolIcon(message.toolName, message.toolMcp)}
      text={message.sent.text}
      chat={message.toolChat}
      files={message.sent.files.length ? sentFiles : null}
      result={typeof props.output === "string" ? props.output : message.result}
      blockedBy={message.toolBlockedBy}
      resultView={toolResult}
      {status}
      {running}
      {expanded}
      {onToggle}
    />
  {:else if message.workflow}
    <WorkflowBlock
      name={message.toolName ?? t("TOOLS")}
      run={message.workflow}
      script={message.text}
      rowKey={message.toolUseId ?? rowId}
      {status}
      {running}
      {expanded}
      {onToggle}
    />
  {:else}
    <ToolBlock
      name={typeof props.tool === "string" ? props.tool : message.toolName}
      mcp={message.toolMcp}
      input={typeof props.input === "string" ? props.input : message.text}
      result={typeof props.output === "string" ? props.output : message.result}
      took={message.durationMs}
      {status}
      blockedBy={message.toolBlockedBy}
      chat={message.toolChat}
      {running}
      {expanded}
      {onToggle}
      resultView={toolResult}
      media={message.resultMedia}
      onMedia={onSharedLink}
      onImageMenu={onSharedMenu}
    />
  {/if}
{/snippet}

{#snippet fileChangeRow(props: Record<string, unknown>)}
  <FileChangeBlock
    path={typeof props.path === "string" ? props.path : (message.path ?? "")}
    tool={message.toolName}
    diffLines={Array.isArray(props.diff_lines) ? diffLinesOf(props) : (message.diffLines ?? [])}
    cell={message.notebookCell}
    labelOnly={message.labelOnly || labelMode}
    {status}
    {running}
    {expanded}
    {onToggle}
  />
{/snippet}

{#snippet agentRow(props: Record<string, unknown>)}
  {const fields = $derived(agentFieldsOf(props))}
  <AgentBlock
    message={{
      ...message,
      text: fields.description ?? message.text,
      toolName: fields.subagentType ?? message.toolName,
      agentRun:
        fields.model || fields.effort
          ? {
              model: fields.model ?? message.agentRun?.model ?? null,
              effort: fields.effort ?? message.agentRun?.effort ?? null,
              agent: message.agentRun?.agent ?? null,
              account: message.agentRun?.account ?? null,
            }
          : message.agentRun,
    }}
    {running}
    {expanded}
    {onToggle}
    {onSharedLink}
    {onSharedMenu}
  />
{/snippet}

{#snippet toolResult(output: string)}
  {const props = $derived({
    tool_use_id: message.toolUseId ?? rowId,
    tool: message.toolName ?? "",
    output,
    isErrored: false,
    isExpanded: true,
  })}
  {#if mods?.state.surface}
    <ModInline {mods} component="ToolResult" instanceId={rowId} {props} engine={resultCode} />
  {:else}
    {@render resultCode(props)}
  {/if}
{/snippet}

{#snippet resultCode(props: Record<string, unknown>)}
  <CodeBlock code={typeof props.output === "string" ? props.output : (message.result ?? "")} lang={t("RESULT")} />
{/snippet}

{#snippet resultText(props: Record<string, unknown>)}
  <PlainText text={typeof props.output === "string" ? props.output : message.text} />
{/snippet}

{#snippet dialogRow()}
  {#if message.interaction && component}
    {@render component(message.interaction, onGrow)}
  {/if}
{/snippet}

<div
  data-row={nested ? message.id : undefined}
  data-tool={nested ? message.toolUseId : undefined}
  class="w-full"
  style="padding-top: {top}; padding-bottom: {bottom}"
>
  {#if message.role === "user"}
    {const props = $derived({ text: userContent(message, server()).body, origin: { kind: "composer" }, isExpanded: false })}
    {#if mods?.state.surface}
      <ModInline {mods} component="UserMessage" instanceId={rowId} {props} engine={userRow} inset />
    {:else}
      {@render userRow(props)}
    {/if}
    {#if message.quickReply}
      <div style="padding-top: {rowGap('user', 'assistant', gapAbove('user', 'assistant'))}">
        {@render assistantRow({ text: message.quickReply })}
      </div>
    {/if}
  {:else if message.role === "assistant"}
    {const props = $derived(message.ephemeral
      ? { command: "", args: "", text: message.text, isErrored: false }
      : { text: message.text, isFirstOfReply: prevRole !== "assistant" })}
    {const site = $derived(rowSite(message) ?? "AssistantMessage")}
    {#if mods?.state.surface}
      <ModInline {mods} component={site} instanceId={rowId} {props} engine={assistantRow} inset />
    {:else}
      {@render assistantRow(props)}
    {/if}
    {#if reply}
      <ReplyActions timestamp={timestamps && settings.showTimestamps ? message.timestamp : null} {...reply} />
    {/if}
  {:else if message.role === "thinking"}
    <Collapsible
      label={t("THINKING")}
      icon={Lightbulb}
      tone="quiet"
      stat={joined(
        timings() && message.durationMs !== null && formatDuration(message.durationMs),
        message.thinkingTokens !== null && plural("TOKENS_COUNT", message.thinkingTokens, formatTokens(message.thinkingTokens)),
      ) || null}
      labelOnly={message.labelOnly || labelMode || !message.text}
      {running}
      {expanded}
      {onToggle}
    >
      <MarkdownText text={message.text} dense class="text-on-surface-variant" />
    </Collapsible>
  {:else if message.role === "working"}
    {#if mods?.state.surface}
      <ModInline {mods} component="Spinner" instanceId={SPINNER_ID} props={spinnerProps} engine={working} />
    {:else}
      {@render working(spinnerProps)}
    {/if}
  {:else if message.role === "tool"}
    {const props = $derived({
      tool_use_id: message.toolUseId ?? rowId,
      tool: message.toolName ?? "",
      input: message.text,
      isRunning: !!running,
      isErrored: false,
      isInterrupted: false,
      isExpanded: !!expanded,
      output: message.result,
    })}
    {#if mods?.state.surface}
      <ModInline {mods} component="ToolUse" instanceId={rowId} {props} engine={toolRow} inset />
    {:else}
      {@render toolRow(props)}
    {/if}
  {:else if message.role === "tool_result"}
    {const props = $derived({
      tool_use_id: message.toolUseId ?? rowId,
      tool: message.toolName ?? "",
      output: message.text,
      isErrored: false,
      isExpanded: !!expanded,
    })}
    <Collapsible label={t("RESULT")} labelOnly={message.labelOnly || labelMode} {expanded} {onToggle}>
      {#if mods?.state.surface}
        <ModInline {mods} component="ToolResult" instanceId={rowId} {props} engine={resultText} />
      {:else}
        {@render resultText(props)}
      {/if}
    </Collapsible>
  {:else if message.role === "summary"}
    <Collapsible label={t("SUMMARY")} {expanded} {onToggle}>
      <MarkdownText text={message.text} dense />
    </Collapsible>
  {:else if message.role === "plan"}
    <PlanBlock markdown={message.text} {expanded} {onToggle} {onSharedLink} />
  {:else if message.role === "interaction"}
    {#if message.interaction}
      {#if message.interaction.kind === "component" && component}
        {#if mods && message.interaction.mod}
          <ModInline
            {mods}
            component="AskUserQuestion"
            instanceId={message.interaction.mod.instanceId}
            props={message.interaction.mod.props}
            engine={dialogRow}
            eager
            inset
          />
        {:else}
          {@render component(message.interaction, onGrow)}
        {/if}
      {:else}
        <InteractionBlock
          data={message.interaction}
          toolName={message.toolName}
          input={message.text}
          {expanded}
          {onToggle}
          onAnswer={onAnswer ?? (() => {})}
        />
      {/if}
    {/if}
  {:else if message.role === "file_change"}
    {const props = $derived({
      tool_use_id: message.toolUseId ?? rowId,
      tool: message.toolName ?? "",
      input: { file_path: message.path ?? "" },
      isRunning: !!running,
      isErrored: false,
      isInterrupted: false,
      isExpanded: !!expanded,
    })}
    {#if mods?.state.surface}
      <ModInline {mods} component="ToolUse" instanceId={rowId} {props} engine={fileChangeRow} inset />
    {:else}
      {@render fileChangeRow(props)}
    {/if}
  {:else if message.role === "media" && message.generated}
    <GeneratedMedia
      generated={message.generated}
      startedAt={message.timestamp}
      onOpen={(url, filename, gallery) => onSharedLink?.(url, filename, gallery)}
      onMenu={onSharedMenu}
    />
    {#if timestamps && message.timestamp !== null && settings.showTimestamps && !message.generated.pending}
      <p class="px-(--page-inset) pt-1 text-caption text-faint select-none">{formatClock(message.timestamp)}</p>
    {/if}
  {:else if message.role === "shared"}
    <SharedBlock files={message.files ?? []} {onSharedLink} {onSharedMenu} {expanded} {onToggle} />
  {:else if message.role === "compact"}
    {#if message.compact}
      <CompactBlock compact={message.compact} {expanded} {onToggle} />
    {/if}
  {:else if message.role === "agent"}
    {const props = $derived({
      tool_use_id: message.toolUseId ?? rowId,
      tool: "Agent",
      input: { description: message.text, subagent_type: message.toolName ?? "" },
      isRunning: !!running,
      isErrored: false,
      isInterrupted: false,
      isExpanded: !!expanded,
    })}
    {#if mods?.state.surface}
      <ModInline {mods} component="ToolUse" instanceId={rowId} {props} engine={agentRow} inset />
    {:else}
      {@render agentRow(props)}
    {/if}
  {:else if message.role === "program"}
    <ProgramBlock {message} {running} {nested} {expanded} {onToggle} {onSharedLink} {onSharedMenu} />
  {:else if message.role === "agent_report"}
    <Collapsible
      label={message.toolName || t("AGENT_REPORT")}
      icon={Bot}
      preview={inOneLine(message.text)}
      labelOnly={labelMode || !message.text.trim()}
      {expanded}
      {onToggle}
    >
      <MarkdownText text={message.text} dense {onSharedLink} {onSharedMenu} />
    </Collapsible>
  {:else if message.role === "session_message"}
    {const content = $derived(userContent(message, server()))}
    <PeerMessageBlock
      name={message.toolName || t("SESSION_MESSAGE")}
      icon={Inbox}
      text={content.body}
      chat={message.toolChat}
      files={content.attachments.length ? receivedFiles : null}
      labelOnly={labelMode || !message.text.trim()}
      {expanded}
      {onToggle}
    />
  {:else if message.role === "scheduled_message"}
    <Collapsible
      label={t("SCHEDULED_MESSAGE")}
      icon={toolIcon("CronCreate", false)}
      preview={message.text}
      labelOnly={labelMode || !message.text.trim()}
      {expanded}
      {onToggle}
    >
      <PlainText text={message.text} />
    </Collapsible>
  {:else if message.role === "usage" && message.usage}
    <div class="w-full px-(--page-inset) select-none">
      <CardPanel dense>
        {#if message.usage.error !== null || !message.usage.windows.length}
          <p class="text-body-md text-on-surface-variant">{usageErrorText(message.usage) ?? t("NO_USAGE_DATA")}</p>
        {:else}
          <UsageWindows windows={message.usage.windows} />
        {/if}
      </CardPanel>
    </div>
  {:else if message.role === "session_info" && message.currentSession}
    <div class="w-full px-(--page-inset)">
      <CardPanel dense rows>
        <SessionFacts session={message.currentSession} />
      </CardPanel>
    </div>
  {:else if message.role === "notification" || message.role === "plugin_message"}
    {const fromPlugin = $derived(message.role === "plugin_message")}
    <Collapsible
      label={fromPlugin ? message.toolName || t("PLUGIN_MESSAGE") : t("NOTIFICATION")}
      icon={fromPlugin ? Puzzle : Bell}
      preview={message.text}
      labelOnly={labelMode || !message.text.trim()}
      {expanded}
      {onToggle}
    >
      <PlainText text={message.text} class="text-on-surface-variant" />
    </Collapsible>
  {:else if message.role === "notice"}
    {const warning = $derived(message.result === "warning")}
    <Collapsible
      label={message.toolName || t("NOTICE")}
      icon={warning ? TriangleAlert : Puzzle}
      preview={message.text}
      labelOnly={labelMode || !message.text.trim()}
      {expanded}
      {onToggle}
      tone={warning ? "warning" : "process"}
    >
      <PlainText text={message.text} class="text-on-surface-variant" />
    </Collapsible>
  {:else if message.role === "hook"}
    <Collapsible
      label={message.toolName || t("HOOKS")}
      icon={CLAUDE_ICONS.hooks}
      preview={message.text}
      labelOnly={labelMode || message.labelOnly}
      {expanded}
      {onToggle}
      tone={message.result === "warning" ? "warning" : "process"}
    >
      {#if message.rawOutput}
        <CodeBlock code={message.text} capped />
      {:else}
        <PlainText text={message.text} class="text-on-surface-variant" />
      {/if}
    </Collapsible>
  {:else if message.role === "api_error"}
    {const warning = $derived(message.result === "warning")}
    {const color = $derived(warning ? "text-orange" : "text-red")}
    <div class="w-full px-(--page-inset)">
      <div
        {@attach gridHeight}
        class="flex gap-2 rounded-panel px-2.5 {TINT_CLASS[warning ? 'orange' : 'red']}"
      >
        <span class="flex h-8 shrink-0 items-center"><TriangleAlert size={14} class={color} /></span>
        <p class="min-w-0 flex-1 py-1.5 text-block wrap-anywhere whitespace-pre-wrap {color}">{message.text}</p>
        {@render resumeButton(color)}
      </div>
    </div>
  {:else if message.role === "info"}
    {const [title, ...detail] = $derived(message.text.split("\n"))}
    {const failure = $derived(message.result === "error")}
    <NoticeCard tone={failure ? "red" : "blue"} icon={failure ? TriangleAlert : Info} {title} detail={detail.join("\n") || null} />
  {:else if message.role === "interrupted"}
    <div class="w-full px-(--page-inset)">
      <div class="flex h-(--chat-head) items-center gap-2 rounded-panel px-2.5 {TINT_CLASS.orange}">
        <TriangleAlert size={14} class="shrink-0 text-orange" />
        <p class="min-w-0 flex-1 text-block text-orange">{t("INTERRUPTED")}</p>
        {@render resumeButton("text-orange")}
      </div>
    </div>
  {:else if message.role === "system"}
    <p class="w-full px-(--page-inset) text-body-sm text-on-surface-variant">{message.text}</p>
  {/if}
</div>
