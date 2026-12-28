<script lang="ts">
  import AppWindow from "@lucide/svelte/icons/app-window";
  import History from "@lucide/svelte/icons/history";
  import Power from "@lucide/svelte/icons/power";
  import RotateCcw from "@lucide/svelte/icons/rotate-ccw";
  import SquareMousePointer from "@lucide/svelte/icons/square-mouse-pointer";
  import Trash from "@lucide/svelte/icons/trash";
  import { untrack, type Snippet } from "svelte";
  import { dismissOpen } from "$lib/app/dismissStack";
  import { openFilePreview, openLocalPreview, openSharedLink, sharedLinkActions } from "$lib/app/filePreview";
  import { navigation, type PreviewRequest } from "$lib/app/navigation.svelte";
  import { screenFor } from "$lib/app/screens";
  import { isEditing } from "$lib/data/paneFocus.svelte";
  import { agentUp } from "$lib/data/agentModels";
  import { heldChatList } from "$lib/data/chatList.svelte";
  import { type BackgroundTask, type ChatMessage, type GalleryFile, type InteractionData, type Resume } from "$lib/data/chatModels";
  import { formatTokens, joined } from "$lib/data/format";
  import { generatedSections, KIND_PROMPTS } from "$lib/data/mediaModels";
  import { KeyGate } from "$lib/data/keyGate.svelte";
  import { liveLimits } from "$lib/data/liveLimits.svelte";
  import { closingLosesWork, FORKING_ACTIVITY, isIdleResident,projectNameOf, sessionIdPreview } from "$lib/data/models";
  import { settings } from "$lib/data/settings.svelte";
  import { SHELL_MARK } from "$lib/data/shellPrompt";
  import { userContent } from "$lib/data/userContent";
  import { t } from "$lib/i18n/index.svelte";
  import { can } from "$lib/platform/appWindow";
  import type { LocalFile } from "$lib/platform/deviceFile";
  import { layout } from "$lib/platform/layout.svelte";
  import { provideMediaSource } from "$lib/platform/nowPlaying";
  import { clipboardImages, onNativePaste, onSharedContent } from "$lib/platform/pastedContent";
  import { selectedText } from "$lib/platform/selection";
  import { optionLabel, signedOutAccount, type CommandOption, type LabeledOption } from "$lib/services/capabilitiesApi";
  import { notifier } from "$lib/services/notifier.svelte";
  import { projectLink } from "$lib/services/fileLinks";
  import { provideFileLinks, provideFindingChanges, provideServer, provideSharedFolder } from "$lib/services/serverContext";
  import { downloadUrl, relativeFromUrl } from "$lib/services/sharedApi";
  import { systemApi } from "$lib/services/systemApi";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import Chip from "$lib/ui/Chip.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import UserText from "./blocks/UserText.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";
  import SecurityKeyDialog from "$lib/ui/SecurityKeyDialog.svelte";
  import { dropZone } from "$lib/app/dragPayload.svelte";
  import DropOverlay from "$lib/ui/DropOverlay.svelte";
  import { fileDrop } from "$lib/ui/fileDrop";
  import FloatDock from "$lib/ui/FloatDock.svelte";
  import NoticeCard from "$lib/ui/NoticeCard.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import { SCROLL_ROW_CLASS } from "$lib/ui/scrollbar";
  import FileActionsPopup from "$lib/ui/FileActionsPopup.svelte";
  import type { MenuPoint } from "$lib/ui/menuSurface";
  import type { FileActionEntry } from "$lib/ui/sharedFileActions";
  import { LINK_LOOKS } from "$lib/ui/linkStatus";
  import { onScreen as watchScreen } from "$lib/ui/onScreen";
  import { activityLook, WAITING_TURN, type StatusLook } from "./activityLook";
  import { WorkClock } from "./workClock.svelte";
  import { startFork } from "./forkFlow";
  import StatusDot from "$lib/ui/StatusDot.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import ModBand from "$lib/screens/mods/ModBand.svelte";
  import ModFullView from "$lib/screens/mods/ModFullView.svelte";
  import { lookSite, THEME_LOOK, THEME_SCENE, type ModCompletions, type ModDecoration, type ModStroke } from "$lib/data/modModels";
  import { BAND_ID, type ModHost } from "$lib/screens/mods/modSurface.svelte";
  import type { SuggestionPicker } from "$lib/markdown/cconnectBlock";
  import { copyText } from "$lib/platform/clipboard";
  import AccountSignInDialog from "$lib/screens/claude/AccountSignInDialog.svelte";
  import VisibilityDialog, { flagOf, flagText } from "$lib/screens/settings/VisibilityDialog.svelte";
  import { chatBackground } from "$lib/data/chatBackground.svelte";
  import { MOD_BACKGROUND } from "$lib/design/backgrounds";
  import ComponentBlock from "./blocks/ComponentBlock.svelte";
  import { providePeerChats } from "./blocks/peerChats";
  import ReplyMessageDialog from "./blocks/ReplyMessageDialog.svelte";
  import ReplyQuote from "./blocks/ReplyQuote.svelte";
  import { RESUME_LOOK } from "./blocks/resume";
  import AgentStatusCard from "./AgentStatusCard.svelte";
  import AgentToolbar from "./AgentToolbar.svelte";
  import { packs } from "$lib/design/packs/registry.svelte";
  import { provideSyntax } from "$lib/design/syntaxScope";
  import { theme } from "$lib/design/theme.svelte";
  import { lookScheme } from "$lib/screens/mods/lookColors";
  import { lookCssOf, windowBackdrop } from "./backdrop.svelte";
  import ChatToolbar from "./ChatToolbar.svelte";
  import ChatWelcome from "./ChatWelcome.svelte";
  import CloseResidentDialog from "./CloseResidentDialog.svelte";
  import Composer from "./Composer.svelte";
  import MessageList from "./MessageList.svelte";
  import RewindDialog, { skippedText } from "./RewindDialog.svelte";
  import SidePanel from "./SidePanel.svelte";
  import ChatTopActions from "./ChatTopActions.svelte";
  import BackgroundTasks from "./BackgroundTasks.svelte";
  import TaskIndicator from "./TaskIndicator.svelte";
  import type { Customization } from "$lib/services/claudeApi";
  import { appendIn, mentionIn } from "./mention";
  import { panes } from "./panes.svelte";
  import { paneRole } from "./paneSurface";
  import { permissionWarning } from "./permissionStyle";
  import { agentTabs } from "$lib/screens/agents/agentTabs.svelte";
  import type { ChatState } from "./state.svelte";
  import { tabs } from "./tabs.svelte";
  import { drawer } from "./drawer.svelte";
  import { leavingTab } from "./leavingTab.svelte";
  import { clipboardFiles } from "$lib/data/pastedFile";
  import { elementLabel } from "$lib/data/pickedElements";
  import { partOfFile } from "$lib/data/replyFile";
  import type { ReplyMark } from "$lib/data/replyTo";

  interface Props {
    chat: ChatState;
    title: string | null;
    viewKey: string;
    primary?: boolean;
    focused?: boolean;
    dockLift?: number;
    instant?: boolean;
    navigationIcon?: Snippet;
    notices?: Snippet;
    onComposerHeight?: (height: number) => void;
  }

  const {
    chat,
    title,
    viewKey,
    primary = false,
    focused = true,
    dockLift = 0,
    instant = false,
    navigationIcon,
    notices,
    onComposerHeight,
  }: Props = $props();

  const SIDE_PEEK = 58;
  const OUTSIDE_TURN = ["usage", "session_info", "reload"];

  provideServer(() => chat.environment);
  provideSharedFolder(() => chat.workingProject ?? "");
  provideFileLinks((href) => (chat.workingProject ? projectLink(chat.workingProject, chat.workingPath, href, chat.environment) : null));
  provideFindingChanges((call, index) => chat.findingChange(call, index));
  provideMediaSource(() => notifier.activate(chat));
  providePeerChats((sessionId) => {
    const session = heldChatList(chat.environment)?.sessions.find((item) => item.sessionId === sessionId);
    if (!session || !chat.opens(session.projectKey)) return null;
    const run = () => panes.revealSession(session, chat.environment?.id ?? null);
    return { label: t("OPEN_IN_NEW_TAB"), icon: AppWindow, active: false, run };
  });

  let confirmCommand = $state<CommandOption | null>(null);
  let rewindOpen = $state(false);
  let purgeViewOpen = $state(false);
  let closingResident = $state(false);
  let confirmingPermission = $state<{ mode: string; warning: string } | null>(null);
  const permissionGate = new KeyGate();
  let queuedId = $state<string | null>(null);
  let signingIn = $state<LabeledOption | null>(null);
  let viewedReply = $state<ReplyMark | null>(null);
  let sharedLink = $state<{ url: string; filename: string; at: MenuPoint | null; answered?: string | null } | null>(null);
  let visibilityOpen = $state(false);
  let sideHeight = $state(SIDE_PEEK);
  let sideDragging = $state(false);
  let composerHeight = $state(0);
  let opening = $state(false);

  const surface = $derived(chat.mods.state.surface);
  const modBackground = $derived(chatBackground.current === MOD_BACKGROUND);
  const overBackdrop = $derived(windowBackdrop.shown);
  const borrowed = $derived(overBackdrop && windowBackdrop.owner !== chat);
  const look = $derived(borrowed ? (windowBackdrop.owner?.mods.look ?? null) : chat.mods.look);
  const scheme = $derived(lookScheme(look, theme.dark));
  const lookCss = $derived(lookCssOf(borrowed ? null : look, modBackground, overBackdrop));
  const bodyCss = $derived(lookCss && !overBackdrop ? `${lookCss}; background-color: var(--c-background)` : lookCss);
  const lookSyntax = $derived.by(() => {
    const id = look?.colors?.codeTheme[scheme];
    return id && packs.hasSyntax(id) ? id : null;
  });

  provideSyntax(() => lookSyntax ?? theme.syntax);

  $effect(() => {
    if (surface && modBackground) return chat.mods.mount(lookSite(THEME_LOOK));
  });

  $effect(() => {
    if (surface && modBackground) return chat.mods.mount(lookSite(THEME_SCENE));
  });

  const closeSide = () => {
    chat.closeSideChat();
    sideHeight = SIDE_PEEK;
  };

  $effect(() => {
    opening = chat.transcriptLoading || chat.forkPending !== null;
  });

  $effect(() => {
    if (queuedId !== null && !chat.queueView.some((entry) => entry.id === queuedId)) queuedId = null;
  });

  $effect(() => {
    onComposerHeight?.(composerHeight);
  });

  const limits = $derived(liveLimits.of(chat.environmentId, chat.effectiveAccount) ?? []);
  const welcomeProject = $derived(
    chat.historyProject ? projectNameOf(chat.historyProjects, chat.historyProject, chat.cwd) : null,
  );
  const keptInTerminal = $derived(!!chat.agent && chat.inTerminal);
  const welcomeLink = $derived(
    chat.agent &&
      !chat.agentStarted &&
      chat.link === "connected" &&
      (chat.agentState?.status ?? "connecting") === "connecting"
      ? "connecting"
      : chat.link,
  );

  const dialogOpen = $derived(
    confirmCommand !== null ||
      confirmingPermission !== null ||
      permissionGate.asking ||
      rewindOpen ||
      queuedId !== null ||
      signingIn !== null ||
      viewedReply !== null ||
      sharedLink !== null ||
      visibilityOpen ||
      navigation.previewOverlay ||
      (layout.mobile && drawer.showing),
  );

  const pickPermission = (mode: string) => {
    const warning = mode ? permissionWarning(mode, chat.effectivePermissionMode) : null;
    if (warning) confirmingPermission = { mode, warning };
    else chat.setPermissionMode(mode);
  };

  const confirmPermission = async (mode: string) => {
    confirmingPermission = null;
    if ((await permissionGate.run((key) => systemApi.checkKey(key))).ok) chat.setPermissionMode(mode);
  };

  const attachPasted = (files: LocalFile[]) => {
    if (!files.length || !canAttach || dialogOpen) return;
    chat.addAttachments(files);
    composer?.focusEnd();
  };

  const onScreen = $derived(focused && navigation.chatActive);

  let inView = $state(false);

  $effect(() => {
    const viewed = chat;
    if (!viewed.agent) return;
    viewed.setShown(inView);
    return () => viewed.setShown(false);
  });

  const onPaste = (event: ClipboardEvent) => {
    if (!onScreen || dismissOpen() || event.defaultPrevented) return;
    const active = document.activeElement;
    if (active instanceof HTMLInputElement) return;
    const data = event.clipboardData;
    const files = clipboardFiles(data);
    if (!files.length) {
      const text = data?.getData("text/plain") ?? "";
      if (!text) {
        void clipboardImages().then(attachPasted);
        return;
      }
      if (dialogOpen || active instanceof HTMLTextAreaElement || (active as HTMLElement | null)?.isContentEditable) return;
      event.preventDefault();
      composer?.place(text, "append");
      return;
    }
    if (!canAttach || dialogOpen) return;
    event.preventDefault();
    attachPasted(files);
  };

  $effect(() => {
    if (!onScreen) return;
    return onNativePaste((files) => canAttach && !dialogOpen && !dismissOpen() && chat.addAttachments(files));
  });

  $effect(() => {
    if (!onScreen || chat.viewOnly || chat.sideOpen) return;
    const attachable = canAttach;
    return onSharedContent(({ files, text }) => {
      if (files.length && !attachable) return false;
      chat.addAttachments(files);
      if (text) appendIn(chat, text);
      return true;
    });
  });

  const sharedPreview = (url: string, name: string): PreviewRequest => {
    const relative = relativeFromUrl(url);
    const generated = relative && chat.generatedWith(relative);
    return {
      url,
      name,
      onDelete: relative ? () => void chat.shared.remove(relative) : null,
      facts: generated ? generatedSections(generated) : [],
    };
  };

  const linkActions = $derived.by((): FileActionEntry[] => {
    const target = sharedLink;
    if (!target) return [];
    const { url, filename: name, answered } = target;
    return sharedLinkActions({
      preview: sharedPreview(target.url, target.filename),
      attach: chat.takesAttachments ? (relative) => chat.addSharedAttachments([{ path: relative, name: target.filename }]) : null,
      mention: chat.media ? null : (path) => mentionIn(chat, path),
      reply: answered && replyCommands ? () => replyCommands.reply(answered, partOfFile({ url, name }, chat.environment)) : null,
    });
  });

  const openShared = (url: string, filename: string, gallery?: GalleryFile[], answered: string | null = null) =>
    openSharedLink(
      {
        ...sharedPreview(url, filename),
        gallery:
          gallery && gallery.length > 1
            ? gallery.map((file) => ({ ...sharedPreview(file.url, file.name), poster: file.poster }))
            : null,
      },
      () => (sharedLink = { url, filename, at: null, answered }),
    );

  const activity = $derived(chat.liveActivity);
  const asking = $derived(activity === WAITING_TURN);

  $effect(() => {
    if (asking && chat.mods.full) chat.mods.leaveFull();
  });
  const busy = $derived(chat.busy);
  const resident = $derived(chat.resident && chat.link === "connected");
  const idle = $derived(chat.link === "connected" && !chat.transcriptLoading && !busy);
  const running = $derived(chat.backgroundView.length > 0);
  const blocked = $derived(
    chat.switching ||
      chat.arriving ||
      leavingTab.id === viewKey ||
      chat.link === "disconnected" ||
      chat.link === "connecting" ||
      (chat.agent
        ? chat.agentState?.status !== "ready"
        : !chat.capabilitiesReady || chat.switchingAccount || !(chat.media || chat.capabilities?.models.length)),
  );
  const actionsEnabled = $derived(chat.media ? chat.takesAttachments : !chat.agent || !blocked);
  const pane = paneRole() ?? "center";

  let forkingReply = $state<ChatMessage | null>(null);

  const rewindNotice = $derived(!chat.viewOnly && chat.rewindNotice);

  $effect(() => {
    if (!chat.replyTo) return;
    untrack(() => {
      if (chat.sideOpen) closeSide();
      composer?.focusEnd();
    });
  });

  const seekReply = async (reply: ReplyMark) => {
    const found = await chat.seek(reply.id);
    if (found !== null) void messageList?.reveal(found, reply.part);
  };

  const seekTask = async (task: BackgroundTask) => {
    const found = await chat.seekTask(task);
    if (found !== null) void messageList?.showBlock(found, task.id);
  };

  const viewReply = async (reply: ReplyMark) => {
    if ((await chat.seek(reply.id)) !== null) viewedReply = reply;
  };

  const replyCommands = $derived(
    chat.agent || chat.media || chat.viewOnly || chat.sessionId === null
      ? null
      : { fork: (reply: ChatMessage) => (forkingReply = reply), reply: (id: string, part: string | null) => chat.replyToMessage(id, part) },
  );

  const quoted = $derived(
    chat.agent
      ? null
      : {
          excerpt: (id: string) => chat.replyExcerpt(id),
          seeking: chat.seeking,
          seek: (reply: ReplyMark) => void seekReply(reply),
          view: (reply: ReplyMark) => void viewReply(reply),
          reply: replyCommands ? (id: string) => replyCommands.reply(id, null) : null,
        },
  );

  const repliesBusy = $derived(!idle || running);

  const resumeTurn = $derived(
    idle && !blocked && !chat.viewOnly
      ? (resume: Resume) => (chat.media ? chat.redraw() : chat.submitText(t(RESUME_LOOK[resume].prompt)))
      : null,
  );
  const signedOut = $derived(chat.agent ? null : signedOutAccount(chat.capabilities, chat.effectiveAccount));
  const chatsWindow = $derived(
    !can.rail &&
      !panes.historyInList(pane) &&
      (!chat.agent || (!!chat.agentState && (chat.agentState.sessions.load || chat.agentState.sessions.resume))),
  );
  const canAttach = $derived(!chat.sideOpen && actionsEnabled);

  const availableCommands = $derived.by(() => {
    if (chat.media) return [];
    if (chat.agent) return chat.connected ? chat.commands : [];
    const all = chat.commands;
    if (chat.sideOpen || !chat.connected) return [];
    const outsideTurn = (command: CommandOption) => OUTSIDE_TURN.includes(command.kind);
    const usable = chat.sessionId !== null ? all : all.filter(outsideTurn);
    return busy ? usable.filter((command) => command.kind === "prompt" || outsideTurn(command)) : usable;
  });

  $effect(() => tabs.syncUrl());

  const sessionCopy = $derived(
    chat.sessionId ? { label: sessionIdPreview(chat.sessionId), value: chat.sessionId } : null,
  );
  const shownActivity = $derived(chat.shownActivity);
  const workingSince = $derived(chat.listedEntry?.activitySince ?? null);
  const clock = new WorkClock(() => workingSince);
  const timed = (look: StatusLook): StatusLook => (look.spinner ? { ...look, text: joined(look.text, clock.workedFor(workingSince)) } : look);

  const status = $derived.by((): StatusLook => {
    if (chat.viewOnly) return { dot: "bg-gray", spinner: false, text: t("TRASH") };
    if (chat.forkPending) return activityLook(FORKING_ACTIVITY, "");
    if (chat.link !== "connected") {
      const look = LINK_LOOKS[chat.link];
      return { dot: look.dot, spinner: look.spinner, text: t(look.text) };
    }
    if (chat.inTerminal) {
      const look = activityLook(shownActivity, sessionCopy?.label ?? t("NEW_CHAT"));
      return timed({ ...look, text: joined(look.text, t("TERMINAL")) });
    }
    const agentStatus = chat.agent ? (chat.agentState?.status ?? "connecting") : "ready";
    if (agentStatus === "connecting") {
      const look = LINK_LOOKS.connecting;
      return { dot: look.dot, spinner: look.spinner, text: t(look.text) };
    }
    if (agentStatus === "auth") return { dot: "bg-orange", spinner: false, text: t("AGENT_SIGN_IN_NEEDED") };
    if (!agentUp(agentStatus)) return { dot: "bg-red", spinner: false, text: t("AGENT_UNAVAILABLE") };
    return timed(activityLook(activity, sessionCopy?.label ?? t("NEW_CHAT")));
  });

  const persistent = $derived(resident || !!status.ring);

  $effect(() =>
    navigation.intercept(() => {
      if (!navigation.chatActive || !chat.sideOpen) return false;
      closeSide();
      return true;
    }),
  );

  let judgedPane: string | null = null;

  const keysFree = () => {
    const active = document.activeElement;
    if (!active || active === document.body || composer?.holdsKeys()) return true;
    return !active.closest("[data-mod-site]") && !isEditing();
  };

  $effect(() => {
    const requested = chat.mods.state.focusRequestedId;
    if (requested === null) judgedPane = null;
    if (!requested || requested === judgedPane || !primary || document.visibilityState !== "visible") return;
    judgedPane = requested;
    untrack(() => {
      if (chat.draft.trim() || dialogOpen || activity === "waiting" || !keysFree()) {
        const held = document.activeElement?.closest("[data-mod-site]");
        chat.mods.act("focus", { id: held ? chat.mods.state.focusedId : null });
        return;
      }
      panes.show("mods");
      chat.mods.act("focus", { id: requested });
      chat.mods.raised = requested;
    });
  });

  let composer = $state<Composer | null>(null);
  let messageList = $state<MessageList | null>(null);
  let lastSelection = "";

  const composerFree = () => !chat.sideOpen && !chat.viewOnly && !dialogOpen;

  const onselectionchange = () => {
    const text = selectedText();
    if (text.trim()) lastSelection = text;
  };

  let wasBusy = false;

  $effect(() => {
    if (wasBusy && !busy) lastSelection = "";
    wasBusy = busy;
  });

  const pickerFor = (working: boolean, send: (text: string) => void): SuggestionPicker | null =>
    chat.viewOnly || working
      ? null
      : {
          pick: (item) => (item.mode === "draft" ? (chat.pendingInput = `${item.text} `) : send(item.text)),
          sends: !blocked,
        };

  const pickSuggestion = $derived(pickerFor(chat.busy, (text) => chat.submitText(text)));
  const pickSideSuggestion = $derived(pickerFor(chat.sideStreaming, (text) => chat.sendSideQuestion(text)));

  $effect(() => {
    const mods = chat.mods;
    const host: ModHost = {
      read: () => ({ text: chat.draft, cursor: composer?.caret() ?? chat.draft.length }),
      fill: (text, mode) => {
        if (!composerFree() || !composer) return false;
        composer.place(text, mode);
        return true;
      },
      suggest: (text) => {
        if (!composerFree() || busy || chat.draft) return false;
        mods.suggestion = text;
        return true;
      },
      copy: (text) => copyText(text),
      selection: () => lastSelection,
      view: (agentId) => {
        if (agentId === null) return true;
        const toolUseId = chat.taskTools.get(agentId);
        const row = chat.messages.find((item) => item.role === "agent" && item.toolUseId === toolUseId);
        if (!row) return false;
        chat.expansion.set(row.id, true);
        void messageList?.showBlock(row.id);
        return true;
      },
      pickSuggestion,
    };
    mods.host = host;
    return () => {
      if (mods.host === host) mods.host = null;
    };
  });

  $effect(() => {
    if (chat.draft || busy) chat.mods.suggestion = null;
  });

  const bandKey = (event: KeyboardEvent, empty: boolean) =>
    empty &&
    /^[0-9]$/.test(event.key) &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.altKey &&
    chat.mods.hotkey("AbovePrompt", BAND_ID, event.key);

  let reported = "";
  let completions = $state<ModCompletions | null>(null);
  let decorations = $state<ModDecoration[]>([]);

  let subagents = $state.raw<Customization[]>([]);

  const loadSubagents = () => {
    const cwd = chat.cwd;
    void chat.claude.customizations(cwd).then((found) => {
      if (found && chat.cwd === cwd) subagents = found.agents;
    });
  };

  const promptEdit = (text: string, cursor: number, stroke: ModStroke | null) => {
    reported = text;
    completions = null;
    void chat.mods.edit(text, cursor, stroke, "person").then((box) => {
      if (!box || box.superseded || chat.draft !== text) return;
      decorations = box.decorations;
      if (box.text === text) return;
      reported = box.text;
      composer?.adopt(box.text, box.cursor);
    });
    void chat.mods.complete(text, cursor).then((found) => {
      if (chat.draft === text) completions = found;
    });
  };

  $effect(() => {
    const draft = chat.draft;
    if (!chat.mods.state.surface || chat.sideOpen || draft === reported) return;
    reported = draft;
    completions = null;
    decorations = [];
    void chat.mods.edit(draft, draft.length, null, "app");
  });
</script>

<svelte:window onpaste={onPaste} />
<svelte:document {onselectionchange} />

<AppTopBar
  title={title ?? chat.untitledName}
  subtitle={status.text}
  subtitleCopy={sessionCopy}
  style={lookCss || undefined}
  {navigationIcon}
>
  {#snippet subtitleLeading()}
    <span class="flex" title={persistent ? t("PERSISTENT_ALIVE") : undefined}>
      <StatusDot
        class={status.dot}
        loading={status.spinner}
        spinnerClass={status.tone}
        ring={persistent}
      />
    </span>
  {/snippet}
  {#snippet actions()}
    {#if chat.viewOnly}
      <TooltipIconButton label={t("RESTORE")} onclick={() => void chat.restoreViewOnly()}>
        <RotateCcw />
      </TooltipIconButton>
      <TooltipIconButton label={t("DELETE")} onclick={() => (purgeViewOpen = true)}>
        <Trash />
      </TooltipIconButton>
    {:else}
      {#if !chat.agent && !chat.media && chat.sessionId !== null && idle && !running}
        <TooltipIconButton
          label={t("REWIND")}
          onclick={() => {
            rewindOpen = true;
            void chat.loadRewindPoints();
          }}
        >
          <RotateCcw />
        </TooltipIconButton>
      {/if}
      {#if isIdleResident(shownActivity)}
        <TooltipIconButton
          label={t("PERSISTENT_CLOSE")}
          onclick={() =>
            closingLosesWork(shownActivity, chat.listedEntry?.kept ?? false) ? (closingResident = true) : chat.closeResident()}
        >
          <Power />
        </TooltipIconButton>
      {/if}
      <BackgroundTasks
        tasks={chat.backgroundView}
        scheduled={chat.scheduledView}
        calls={chat.callsView}
        mods={chat.mods}
        onSeek={(task) => void seekTask(task)}
        onStop={(id) => chat.stopTask(id)}
        onCancel={(id) => void chat.cancelScheduled(id)}
      />
      <TaskIndicator todos={chat.todosView} />
      {#if chatsWindow}
        <TooltipIconButton label={t("CHATS")} onclick={() => (panes.history[pane] = true)}>
          <History />
        </TooltipIconButton>
      {/if}
    {/if}
    <ChatTopActions
      agent={!!chat.agent}
      {primary}
      {pane}
      onNew={() => (chat.agent ? agentTabs.restart(chat) : chat.viewOnly ? chat.closeViewOnly() : chat.newSession())}
    />
  {/snippet}
</AppTopBar>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  {@attach dropZone({
    accepts: (payload) => payload.files.length > 0 && !chat.viewOnly && canAttach,
    drop: (payload) => chat.addSharedAttachments(payload.files),
  })}
  {@attach fileDrop({
    accepts: () => !chat.viewOnly && canAttach,
    drop: (files) => chat.addAttachments(files),
  })}
  {@attach watchScreen((shown) => (inView = shown))}
  style={bodyCss || undefined}
  class="{overBackdrop ? 'over-backdrop' : ''} relative isolate flex min-h-0 flex-1 flex-col"
>
  <DropOverlay />
  <div class="relative min-h-0 flex-1" style="--composer-height: {composerHeight}px">
    {#if opening}
      <CenteredProgress class="absolute inset-0 z-10" />
    {:else if !chat.listView.length && !keptInTerminal && (chat.agent || !chat.sessionId || chat.link === "disconnected") && !chat.streamingView}
      <ChatWelcome
        project={welcomeProject}
        link={welcomeLink}
        icon={chat.agent ? screenFor("agents").icon : undefined}
      />
    {/if}
    <div
      class="overflow-hidden {opening ? 'opacity-0' : ''} {sideDragging || instant
        ? ''
        : 'transition-[height] duration-[350ms] ease-[cubic-bezier(0.33,1,0.68,1)]'}"
      style="height: {chat.sideOpen ? Math.max(0, 100 - sideHeight) : 100}%"
    >
      {#key viewKey}
        <MessageList
          bind:this={messageList}
          title={chat.listed?.title ?? t("APP_NAME")}
          column={!settings.chatFullWidth}
          messages={chat.listView}
          calls={chat.callsView}
          backgroundTasks={chat.backgroundView}
          onSeekTask={(task) => void seekTask(task)}
          streaming={chat.streamingView}
          busy={chat.busyView}
          compacting={chat.compactingView}
          streamStatus={chat.streamStatusView}
          apiRetry={chat.apiRetryView}
          visibility={{
            thinking: chat.showThinking,
            toolUse: chat.showToolUse,
            fileChange: chat.showFileChange,
            compact: chat.showCompact,
            steps: chat.effectiveVisibility.steps,
            timings: chat.effectiveVisibility.timings,
          }}
          onAnswer={(requestId, optionId) => chat.answerInteraction(requestId, optionId)}
          onLoadOlder={() => chat.loadOlder()}
          onEarlier={chat.transcriptExhausted && chat.earlierCompaction ? () => chat.loadEarlier() : null}
          earlierLoading={chat.transcriptPaging}
          bind:follow={chat.followBottom}
          onSharedLink={openShared}
          onSharedMenu={(url, filename, at, answered) => (sharedLink = { url, filename, at, answered })}
          onSuggest={pickSuggestion}
          sessionId={chat.sessionId}
          timestamps={!chat.agent}
          replies={replyCommands}
          {quoted}
          {repliesBusy}
          onResume={resumeTurn}
          onSignIn={signedOut && !chat.viewOnly ? () => (signingIn = signedOut) : null}
          onOpenQueued={(id) => (queuedId = id)}
          mods={chat.mods}
          expansion={chat.expansion}
          savedTop={chat.scrollTop}
          onScrollTop={(top) => (chat.scrollTop = top)}
          {component}
          bottomInset={dockLift}
        />
      {/key}
    </div>
    {#if notices || chat.mods.toasts.length || rewindNotice || chat.rewindShortfall || chat.loweredCompact}
      <FloatDock stacked>
        {@render notices?.()}
        {#if chat.loweredCompact}
          {const lowered = $derived(chat.loweredCompact)}
          <NoticeCard
            text={t("COMPACT_LOWERED", formatTokens(lowered.at), formatTokens(lowered.window))}
            actionLabel={t("COMPACT_KEEP", formatTokens(lowered.window))}
            onAction={() => void chat.answerLoweredCompact(lowered.window)}
            onDismiss={() => void chat.answerLoweredCompact(null)}
          />
        {/if}
        {#if chat.rewindShortfall}
          {const shortfall = $derived(chat.rewindShortfall)}
          <NoticeCard
            text={shortfall.error ? t("REWIND_PARTIAL", shortfall.error) : skippedText(shortfall)}
            onDismiss={() => (chat.rewindShortfall = null)}
          />
        {/if}
        {#if rewindNotice}
          <NoticeCard
            text={t("REWIND_PENDING")}
            actionLabel={t("UNDO")}
            onAction={() => void chat.cancelRewind()}
            onDismiss={() => chat.hideRewindNotice()}
          />
        {/if}
        {#each chat.mods.toasts as toast (toast.id)}
          <NoticeCard text={toast.text} onDismiss={() => chat.mods.dismissToast(toast.id)} />
        {/each}
      </FloatDock>
    {/if}
    {#if chat.sideOpen}
      <SidePanel
        messages={chat.sideMessages}
        height={sideHeight}
        {instant}
        onHeight={(value) => (sideHeight = value)}
        onDragging={(value) => (sideDragging = value)}
        onClear={() => chat.clearSideChat()}
        streaming={chat.sideStreaming}
        onSuggest={pickSideSuggestion}
        onClose={closeSide}
        onAnswer={(requestId, optionId) => chat.answerInteraction(requestId, optionId)}
        {component}
        bottomInset={dockLift}
        glass={overBackdrop}
        column={!settings.chatFullWidth}
      />
    {/if}
  </div>

  {#if !chat.viewOnly && !chat.forkPending}
    <div class="relative z-30 shrink-0" bind:clientHeight={composerHeight}>
      {#snippet band()}
        {#if chat.agent}
          <AgentStatusCard {chat} />
        {:else}
          <ModBand
            mods={chat.mods}
            draft={!!chat.draft}
            shell={!chat.sideOpen && chat.shellAvailable && chat.draft.startsWith(SHELL_MARK)}
            working={busy}
            hidden={chat.sideOpen}
            {instant}
            active={focused}
          />
        {/if}
      {/snippet}
      <Composer
        {band}
        mods={chat.mods}
        column={!settings.chatFullWidth}
        bind:this={composer}
        ghost={chat.sideOpen ? null : chat.mods.suggestion}
        onKey={chat.sideOpen ? undefined : bandKey}
        onEdit={chat.sideOpen ? undefined : promptEdit}
        completions={chat.sideOpen ? null : completions}
        decorations={chat.sideOpen ? [] : decorations}
        {focused}
        blocked={blocked || (!!chat.media && !chat.draft.trim())}
        {actionsEnabled}
        placeholder={chat.media ? t(KIND_PROMPTS[chat.media.kind]) : undefined}
        streaming={chat.sideOpen ? chat.sideStreaming : busy}
        draft={chat.sideOpen ? chat.sideDraft : chat.draft}
        onDraft={(value) => (chat.sideOpen ? (chat.sideDraft = value) : (chat.draft = value))}
        attachments={chat.sideOpen ? [] : chat.attachments}
        elements={chat.sideOpen ? [] : chat.elements}
        onRemoveElement={(id) => chat.removeElement(id)}
        uploading={!chat.sideOpen && chat.uploading}
        queue={chat.sideOpen || chat.quickReply ? [] : chat.visibleQueue}
        onOpenQueued={(item) => (queuedId = item.id)}
        commands={availableCommands}
        agents={chat.sideOpen || chat.agent || chat.media ? [] : subagents}
        onMention={chat.sideOpen || chat.agent || chat.media ? null : loadSubagents}
        pendingInput={chat.pendingInput}
        onConsumePending={() => chat.consumePendingInput()}
        onSend={(text) => (chat.sideOpen ? chat.sendSideQuestion(text) : chat.media ? chat.sendPrompt(text) : chat.submit(text))}
        history={() => chat.userHistory()}
        onCommand={(command) =>
          command.requireConfirmation ? (confirmCommand = command) : chat.runCommand(command)}
        onInterrupt={() => (chat.sideOpen ? chat.stopSide() : chat.interrupt())}
        shellAvailable={!chat.sideOpen && !chat.media && chat.shellAvailable}
        shellLocked={chat.shellLocked}
        shellHistory={chat.shellHistory}
        onShell={(command) => chat.runShell(command)}
        onAttach={chat.sideOpen ? null : (files) => chat.addAttachments(files)}
        onRemoveAttachment={(id) => chat.removeAttachment(id)}
        onOpenAttachment={(item) =>
          item.file
            ? void openLocalPreview(item.file, item.name)
            : openFilePreview({ url: downloadUrl(item.path, chat.environment), name: item.name, onDelete: null })}
        onCloseSide={chat.sideOpen ? closeSide : null}
        sessionColor={chat.sessionColor}
        controls={chat.sideOpen ? undefined : controls}
        quote={chat.replyTo && !chat.sideOpen ? replyQuote : null}
      />
    </div>
  {/if}
</div>

{#snippet replyQuote()}
  {#if chat.replyTo}
    {const reply = $derived(chat.replyTo)}
    {const target = $derived(reply.id)}
    <ReplyQuote
      {reply}
      excerpt={reply.excerpt ?? chat.replyExcerpt(target)}
      seeking={chat.seeking === target}
      onSeek={() => void seekReply(reply)}
      onView={() => void viewReply(reply)}
      onRemove={() => chat.clearReply()}
      class="bg-surface-variant"
    />
  {/if}
{/snippet}

{#snippet controls()}
  {#if chat.agent}
    <AgentToolbar
      agent={chat.agentState}
      link={chat.link}
      loading={chat.transcriptLoading}
      contextTokens={chat.contextView}
      contextWindow={chat.contextWindow}
      simpleMode={chat.effectiveVisibility.simple}
      onOption={(id, value) => chat.setAgentOption(id, value)}
      onVisibility={() => (visibilityOpen = true)}
    />
  {:else}
    <ChatToolbar
      capabilities={chat.capabilities}
      ready={chat.capabilitiesReady}
      connecting={chat.link === "connecting" && !chat.reconnecting}
      disconnected={chat.link === "disconnected"}
      loading={chat.transcriptLoading}
      model={chat.effectiveModel}
      modelSelected={chat.modelOverride}
      effortSelected={chat.effortOverride}
      ultracode={chat.effectiveUltracode}
      permissionMode={chat.effectivePermissionMode}
      permissionSelected={chat.permissionOverride}
      account={chat.effectiveAccount}
      switching={chat.switchingAccount}
      accountSelected={chat.accountOverride}
      onAccount={(value) => chat.setAccount(value)}
      streamTokens={chat.effectiveStreamTokens}
      contextTokens={chat.contextView}
      cache={resident ? chat.cacheView : null}
      autoCompact={chat.autoCompact}
      compactWindow={chat.compactWindow}
      mediaBytes={chat.mediaView}
      {limits}
      media={chat.media}
      started={chat.started}
      onMedia={(choice) => chat.setMedia(choice)}
      onModel={(value) => chat.setModel(value)}
      onEffort={(value) => chat.setEffort(value)}
      onUltracode={(on) => chat.setUltracode(on)}
      onPermissionMode={pickPermission}
      onStreamTokens={(value) => chat.setStreamTokens(value)}
      streamingSelected={flagText(chat.streamingOverride)}
      simpleMode={chat.effectiveVisibility.simple}
      onVisibility={() => (visibilityOpen = true)}
      onQuickChat={() => (chat.sideOpen ? closeSide() : chat.openSideChat())}
      quickChatActive={chat.sideMessages.length > 0}
    />
  {/if}
{/snippet}

{#snippet component(data: InteractionData, onGrow: (grow: () => void, anchor: HTMLElement | null) => void)}
  <ComponentBlock
    {data}
    {onGrow}
    colors={chat.capabilities?.colors ?? []}
    onValue={(id, value) => chat.setComponentValue(data.requestId, id, value)}
    onPick={(id, value, multiple) => chat.toggleComponentOption(data.requestId, id, value, multiple)}
    onSubmit={(action) => chat.submitComponent(data.requestId, action)}
    onDismiss={(via) => chat.declineQuestions(data.requestId, via)}
    onPage={(index) => chat.setActivePage(data.requestId, index)}
    onPreviewOpen={openShared}
    onUpload={(file, onProgress) => chat.uploadComponentFile(file, onProgress)}
  />
{/snippet}

{#if forkingReply}
  {const reply = $derived(forkingReply)}
  <ConfirmDialog
    title={t("CHAT_FORK")}
    text={t("FORK_CONFIRM_HERE")}
    confirmLabel={t("CHAT_FORK")}
    onConfirm={() => {
      const source = chat.forkSource();
      if (source) void startFork(chat, source, reply.uuid, (session) => panes.openSession(session, pane));
      forkingReply = null;
    }}
    onDismiss={() => (forkingReply = null)}
  />
{/if}

{#if chat.mods.fullPane && !asking}
  <ModFullView mods={chat.mods} pane={chat.mods.fullPane} />
{/if}

{#if rewindOpen}
  <RewindDialog
    points={chat.rewindPoints}
    earlier={chat.rewindEarlier !== null}
    earlierBusy={chat.rewindEarlierBusy}
    onEarlier={() => void chat.loadEarlierRewindPoints()}
    loading={chat.rewindLoading}
    target={chat.rewindTarget}
    preview={chat.rewindPreview}
    busy={chat.rewindBusy}
    onSelect={(point) => void chat.selectRewindPoint(point)}
    onBack={() => chat.clearRewindTarget()}
    onRewind={(mode) =>
      void chat.rewind(mode).then((done) => {
        if (done) rewindOpen = false;
      })}
    onFork={() => {
      const point = chat.rewindTarget;
      const source = chat.forkSource();
      if (!point || !source) return;
      chat.dismissRewind();
      rewindOpen = false;
      void startFork(
        chat,
        source,
        point.rewindId,
        (session) => panes.openSession(session, pane),
        (forked) => forked.restoreComposer(point.text),
      );
    }}
    onDismiss={() => {
      chat.dismissRewind();
      rewindOpen = false;
    }}
  />
{/if}

{#if visibilityOpen}
  {const local = $derived(settings.visibility)}
  {const remote = $derived(chat.serverVisibility)}
  <VisibilityDialog
    server={{
      simple: flagText(remote.simple),
      steps: flagText(remote.steps),
      thinking: remote.thinking,
      toolUse: remote.tool_use,
      fileChange: remote.file_change,
      hooks: remote.hooks,
      notices: remote.notices,
      compact: remote.compact,
      tokens: flagText(remote.tokens),
      timings: flagText(remote.timings),
    }}
    simple={flagText(local.simple)}
    steps={flagText(local.steps)}
    thinking={local.thinking ?? ""}
    toolUse={local.tool_use ?? ""}
    fileChange={local.file_change ?? ""}
    hooks={local.hooks ?? ""}
    notices={local.notices ?? ""}
    compact={local.compact ?? ""}
    tokens={flagText(local.tokens)}
    timings={flagText(local.timings)}
    onConfirm={(values) => {
      tabs.applyVisibility({
        simple: flagOf(values.simple),
        steps: flagOf(values.steps),
        thinking: values.thinking || null,
        tool_use: values.toolUse || null,
        file_change: values.fileChange || null,
        hooks: values.hooks || null,
        notices: values.notices || null,
        compact: values.compact || null,
        tokens: flagOf(values.tokens),
        timings: flagOf(values.timings),
      });
      agentTabs.syncVisibility();
      visibilityOpen = false;
    }}
    onDismiss={() => (visibilityOpen = false)}
  />
{/if}

{#if sharedLink}
  <FileActionsPopup title={sharedLink.filename} actions={linkActions} at={sharedLink.at} onDismiss={() => (sharedLink = null)} />
{/if}

{#if queuedId && !navigation.preview}
  {const item = $derived(chat.queueView.find((entry) => entry.id === queuedId) ?? null)}
  {#if item}
    {#snippet removeQueued(variant: "danger" | "destructive")}
      <Button
        {variant}
        onclick={() => {
          chat.removeQueued(item.id);
          queuedId = null;
        }}
      >
        {t("DELETE")}
      </Button>
    {/snippet}
    <CompactDialog title={t("QUEUED_MESSAGE")} onDismiss={() => (queuedId = null)}>
      {#snippet buttons()}
        {const sendable = $derived(chat.canSendNow(item.id))}
        {#if sendable}
          {@render removeQueued("danger")}
        {/if}
        <Button onclick={() => (queuedId = null)} variant="outlined">{t("CANCEL")}</Button>
        {#if sendable}
          <Button
            onclick={() => {
              chat.sendQueuedNow(item.id);
              queuedId = null;
            }}
          >
            {t("SEND_NOW")}
          </Button>
        {:else}
          {@render removeQueued("destructive")}
        {/if}
      {/snippet}
      {const queued = $derived(userContent({ ...item, images: null }, chat.environment))}
      {#if queued.said.some((part) => part.reply || part.body)}
        <CardPanel dense class="gap-1.5">
          {#each queued.said as part, index (index)}
            {#if part.reply}
              {const mark = $derived(part.reply)}
              <ReplyQuote
                reply={mark}
                excerpt={chat.replyExcerpt(mark.id)}
                onSeek={() => {
                  void seekReply(mark);
                  queuedId = null;
                }}
                onView={() => {
                  void viewReply(mark);
                  queuedId = null;
                }}
                class="bg-hover"
              />
            {/if}
            {#if part.body}
              <p class="selectable text-body-md wrap-anywhere whitespace-pre-wrap">
                <UserText
                  runs={part.runs}
                  onOpen={(url, name) => openFilePreview({ url, name, onDelete: null })}
                  onMenu={(url, filename, at) => {
                    queuedId = null;
                    sharedLink = { url, filename, at };
                  }}
                />
              </p>
            {/if}
          {/each}
        </CardPanel>
      {/if}
      {#if queued.elements.length}
        <div class="{SCROLL_ROW_CLASS} mt-2 flex gap-1.5">
          {#each queued.elements as element, index (index)}
            <Chip name={elementLabel(element)} icon={SquareMousePointer} />
          {/each}
        </div>
      {/if}
      {#if queued.attachments.length}
        <div class="{SCROLL_ROW_CLASS} mt-2 flex gap-1.5">
          {#each queued.attachments as attachment (attachment.url)}
            <Chip
              name={attachment.name}
              icon={fileIcon(attachment.name)}
              onclick={item.upload ? undefined : () => openFilePreview({ url: attachment.url, name: attachment.name, onDelete: null })}
              onmenu={item.upload
                ? null
                : (at) => {
                    queuedId = null;
                    sharedLink = { url: attachment.url, filename: attachment.name, at };
                  }}
            />
          {/each}
        </div>
      {/if}
    </CompactDialog>
  {/if}
{/if}

{#if signingIn}
  <AccountSignInDialog account={signingIn} api={chat.accounts} onDismiss={() => (signingIn = null)} />
{/if}

{#if viewedReply && !navigation.preview}
  {const reply = $derived(viewedReply)}
  {const message = $derived(chat.messages.find((item) => item.uuid === reply.id) ?? null)}
  {#if message}
    <ReplyMessageDialog
      {message}
      onSeek={() => {
        void seekReply(reply);
        viewedReply = null;
      }}
      onDismiss={() => (viewedReply = null)}
    />
  {/if}
{/if}

{#if confirmCommand}
  {const command = $derived(confirmCommand)}
  <ConfirmDialog
    title="/{command.name}"
    text={command.description}
    confirmLabel={t("CONFIRM")}
    onConfirm={() => {
      chat.runCommand(command);
      confirmCommand = null;
    }}
    onDismiss={() => (confirmCommand = null)}
  />
{/if}

{#if confirmingPermission}
  {const { mode, warning } = $derived(confirmingPermission)}
  <ConfirmDialog
    title={optionLabel(chat.capabilities?.permissionModes, mode)}
    text={t(warning)}
    confirmLabel={t("CONFIRM")}
    danger
    gate={permissionGate}
    onConfirm={() => void confirmPermission(mode)}
    onDismiss={() => (confirmingPermission = null)}
  />
{/if}

{#if permissionGate.asking}
  <SecurityKeyDialog
    rejected={permissionGate.rejected}
    onConfirm={(key) => permissionGate.confirm(key)}
    onDismiss={() => permissionGate.dismiss()}
  />
{/if}

{#if closingResident}
  <CloseResidentDialog onConfirm={() => chat.closeResident()} onDismiss={() => (closingResident = false)} />
{/if}

{#if purgeViewOpen && chat.viewOnly}
  {const target = $derived(chat.viewOnly)}
  <ConfirmDialog
    title={t("DELETE")}
    text={t("DELETE_CONVERSATION_CONFIRM", target.title ?? sessionIdPreview(target.sessionId))}
    confirmLabel={t("DELETE")}
    danger
    onConfirm={() => {
      void chat.purgeViewOnly();
      purgeViewOpen = false;
    }}
    onDismiss={() => (purgeViewOpen = false)}
  />
{/if}
