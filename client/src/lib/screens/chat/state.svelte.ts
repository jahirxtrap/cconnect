import { tick, untrack } from "svelte";
import type { ApiRetry } from "$lib/data/apiRetry";
import { chatListFor, holdChatList } from "$lib/data/chatList.svelte";
import { formatTokens, joined } from "$lib/data/format";
import { pendingForks, type PendingFork } from "$lib/data/pendingForks.svelte";
import { serverSettings } from "$lib/data/serverSettings.svelte";
import { serverStatus } from "$lib/data/serverStatus.svelte";
import { dayIndex, MILLIS_PER_SECOND } from "$lib/data/time";
import {
  AGENT_LAUNCHED,
  componentValues,
  emptyInteraction,
  holdsTool,
  IN_CHAT_OPTIONS,
  isPending,
  message as newMessage,
  OPTION_LABEL_KEYS,
  NO_CALLS,
  quotedRow,
  sameMedia,
  VALUE_SEPARATOR,
  WAITING_STATUS,
  withoutRows,
  type ChatMessage,
  type CompactData,
  type ComponentElement,
  type ComponentType,
  type ConnectionState,
  type CurrentSession,
  type Generated,
  type MediaChoice,
  type InteractionData,
  type InteractionOption,
  type InteractionRequest,
  type LiveCalls,
  type QueuedMessage,
  type ResultMedia,
  type Role,
  type ScheduledPrompt,
  type TodoItem,
  type BackgroundTask,
} from "$lib/data/chatModels";
import type { ResultMedia as MediaRef } from "$lib/contract/chatEvents";
import { agentFailureText, agentStopText, sessionTitle, type AgentState } from "$lib/data/agentModels";
import { emptyModState, type ModState } from "$lib/data/modModels";
import {
  BACKGROUND_ACTIVITY,
  COMPACTING_ACTIVITY,
  isBusyActivity,
  projectKeyOf,
  sessionInfo,
  sessionLabel,
  type ChatCategory,
  type ProjectInfo,
  type SessionInfo,
} from "$lib/data/models";
import { fileNameOf } from "$lib/data/paths";
import type { PromptCache } from "$lib/data/promptCache";
import { liveLimits } from "$lib/data/liveLimits.svelte";
import { isVisible, parseSessionMessage, type SessionMessage } from "$lib/data/sessionMessages";
import { withElements, type PickedElement } from "$lib/data/pickedElements";
import {
  excerptOf,
  repliesIn,
  withoutReplies,
  withReply,
  type ReplyExcerpt,
  type ReplyExcerpts,
  type ReplyTarget,
} from "$lib/data/replyTo";
import { userContent, userParts } from "$lib/data/userContent";
import { reloadText } from "$lib/data/reload";
import { settings } from "$lib/data/settings.svelte";
import type { LocalFile } from "$lib/platform/deviceFile";
import { readsNow, speech, speechKey } from "$lib/platform/speech.svelte";
import { terminalTabs } from "$lib/data/terminalTabs.svelte";
import { securityKeys } from "$lib/data/securityKeys.svelte";
import { promptLine, shellInput, shellRunOf } from "$lib/data/shellPrompt";
import { grownRun, type WorkflowRun } from "$lib/data/workflowRun";

const NOTICE_TEXTS: Record<NonNullable<EventOf<"notice">["key"]>, string> = { disk_full: "NOTICE_DISK_FULL" };

const failureText = ({ message, signedOut }: EventOf<"api_error">): string =>
  signedOut ? t("ACCOUNT_SIGNED_OUT", signedOut) : message;

const PREFILLED_TYPES = new Set<ComponentType>(["input", "notes", "path", "file", "color"]);

const componentDefaults = (blocks: ComponentElement[]): Record<string, string> =>
  Object.fromEntries(
    blocks.flatMap((element): [string, string][] => {
      if (element.type === "page" || element.type === "group") {
        return Object.entries(componentDefaults(element.blocks));
      }
      if (!element.id) return [];
      if (element.type === "toggle") return [[element.id, String(element.checked)]];
      if (element.type === "slider") return [[element.id, element.value ?? String(element.min ?? 0)]];
      if (PREFILLED_TYPES.has(element.type)) return [[element.id, element.value ?? ""]];
      return [];
    }),
  );

type EventOf<K extends ServerEvent["type"]> = Extract<ServerEvent, { type: K }>;

const shownComponent = (event: EventOf<"component">): InteractionData => ({
  ...emptyInteraction("shown", "component"),
  title: event.title,
  titleKey: event.titleKey,
  icon: event.icon,
  blocks: event.blocks,
});

const requestedInteraction = (event: InteractionRequest): InteractionData => ({
  ...emptyInteraction(event.requestId, event.kind),
  options: event.options,
  reason: event.reason,
  title: event.title,
  titleKey: event.titleKey,
  icon: event.icon,
  blocks: event.blocks,
  submitLabel: event.submitLabel,
  submitKey: event.submitKey,
  dismiss: event.dismiss,
  present: event.present,
  variant: event.variant,
  mod: event.mod,
  values: componentDefaults(event.blocks),
});

const thoughtFields = (event: EventOf<"thinking">): Partial<ChatMessage> => ({
  text: event.text,
  labelOnly: event.labelOnly,
});

const grownThought = (row: ChatMessage, event: EventOf<"thinking">): Partial<ChatMessage> | null =>
  event.more || row.durationMs === null ? { text: row.text + event.text } : null;

const toolFields = (event: EventOf<"tool_use">): Partial<ChatMessage> => ({
  text: event.input ?? "",
  toolName: event.name,
  toolMcp: event.mcp,
  toolStandalone: event.standalone,
  toolUseId: event.id,
  result: event.result,
  query: event.query,
  statements: event.statements,
  findings: event.findings,
  sent: event.sent,
  toolChat: event.chat,
});

const fileChangeFields = (event: EventOf<"file_change">): Partial<ChatMessage> => ({
  toolUseId: event.id,
  toolName: event.tool,
  path: event.path,
  diffLines: event.diffLines,
  notebookCell: event.notebookCell,
  labelOnly: event.labelOnly,
});

const hookFields = (event: EventOf<"hook">): Partial<ChatMessage> => ({
  text: event.text,
  toolName: joined(event.event, event.matcher),
  result: event.level,
  labelOnly: !event.text,
  rawOutput: event.raw,
});

const compactOf = ({ trigger, preTokens, postTokens, summary }: CompactData): CompactData => ({
  trigger,
  preTokens,
  postTokens,
  summary,
});

interface Effective {
  simple: boolean;
  steps: boolean;
  tokens: boolean;
  timings: boolean;
  thinking: string;
  tool_use: string;
  file_change: string;
  hooks: string;
  notices: string;
  compact: string;
}

interface HeldView {
  queue: QueuedMessage[];
  contextTokens: number | null;
  promptCache: PromptCache | null;
  mediaBytes: number | null;
  backgroundTasks: BackgroundTask[];
  todos: TodoItem[];
  calls: LiveCalls;
  scheduled: ScheduledPrompt[];
  streaming: boolean;
  busy: boolean;
  compacting: boolean;
  streamStatus: string | null;
  apiRetry: ApiRetry | null;
}

interface Chosen<T> {
  value: T;
  under: string;
}

interface SideChat {
  messages: ChatMessage[];
  sessionId: string | null;
  streaming: boolean;
}
import { i18n, t } from "$lib/i18n/index.svelte";
import { floatNotice } from "$lib/ui/floatNotice.svelte";
import { AWAITING_TITLES, notifier } from "$lib/services/notifier.svelte";
import { agentFoldersOf, agentSessionsFor } from "$lib/services/agentSessionsWatch.svelte";
import { agents } from "$lib/services/agents.svelte";
import { createAccountsApi } from "$lib/services/accountsApi";
import { createAgentsApi } from "$lib/services/agentsApi";
import { backend, baseUrlOf, lockedProjectOf, openableIn } from "$lib/services/backend.svelte";
import {
  accountLabel,
  commandIn,
  createCapabilitiesApi,
  effortLevelsFor,
  modelLabel,
  optionLabel,
  servedModel,
  type Capabilities,
  type CommandOption,
} from "$lib/services/capabilitiesApi";
import { ChatSocket, type Generation, type ServerEvent, type SideExchange } from "$lib/services/chatSocket";
import { createClaudeApi } from "$lib/services/claudeApi";
import { createSharedApi } from "$lib/services/sharedApi";
import { createHttp } from "$lib/services/http";
import { createSettingsApi } from "$lib/services/settingsApi";
import { listTerminals } from "$lib/services/terminalApi";
import {
  createSessionsApi,
  type FileChange,
  type MessagesPage,
  type RewindPoint,
  type RewindPreview,
  type TrashedSession,
} from "$lib/services/sessionsApi";
import type { SharedFile } from "$lib/app/dragPayload.svelte";
import { uploadAttachment, UPLOAD_DIR } from "$lib/services/uploadApi";
import { ModSurface } from "$lib/screens/mods/modSurface.svelte";
import { BlockExpansion } from "./blockExpansion.svelte";
import type { ChatSpot } from "./chatSpot";
import { Upload } from "./upload.svelte";

const DEFAULTS = {
  permissionMode: "bypassPermissions",
  model: "default",
  effort: "xhigh",
  account: "default",
};

const HISTORY_PAGE = 100;
const SEEK_PAGE = 500;
const DAY_SEEK = "day";
const NO_TIMES: number[] = [];
const COMPACT_COMMAND = "/compact";

const compacts = (body: string) => body === COMPACT_COMMAND || body.startsWith(`${COMPACT_COMMAND} `);

const sharedPath = (path: string) => path.replace(/^uploads\//, "");

const sideHistory = (messages: ChatMessage[]): SideExchange[] => {
  const history: SideExchange[] = [];
  for (const item of messages) {
    const last = history.at(-1);
    if (item.role === "user") history.push({ question: item.text, response: "" });
    else if (item.role === "assistant" && last) last.response = last.response ? `${last.response}\n\n${item.text}` : item.text;
  }
  return history.filter((exchange) => exchange.response.trim());
};

const withoutLiveCompact = (items: ChatMessage[]) =>
  items.filter((item) => !(item.role === "compact" && item.sourceIndex < 0));

const matchKey = (item: ChatMessage): string | null => {
  if (item.toolUseId) return `${item.role}:${item.toolUseId}`;
  const text = item.text.trim();
  return text ? `${item.role}:${text}` : null;
};

const placeKey = (item: ChatMessage): string => matchKey(item) ?? item.role;

const inPlaceOf = (shown: ChatMessage[], rows: ChatMessage[]): ChatMessage[] => {
  const places = new Map<string, ChatMessage[]>();
  for (const item of shown) {
    const held = places.get(placeKey(item));
    if (held) held.push(item);
    else places.set(placeKey(item), [item]);
  }
  return rows
    .toReversed()
    .map((item) => {
      const held = places.get(placeKey(item))?.pop();
      return held ? { ...item, id: held.id, children: inPlaceOf(held.children, item.children) } : item;
    })
    .reverse();
};

const promptAt = (loaded: ChatMessage[], live: ChatMessage[], known: ChatMessage[]): number => {
  const prompt = live.find((item) => item.role === "user");
  if (!prompt) return loaded.length;
  const at = prompt.uuid ? loaded.findIndex((item) => item.uuid === prompt.uuid) : -1;
  if (at >= 0) return at;
  const last = loaded.findLastIndex((item) => item.role === "user");
  const written = last >= 0 && !known.some((item) => item.uuid !== null && item.uuid === loaded[last].uuid);
  return written && loaded[last].text.trim() === prompt.text.trim() ? last : loaded.length;
};

const AGENT_CHILD_ROLES: Role[] = ["thinking", "assistant", "tool", "file_change", "hook"];
const PARENT_ROLES: Role[] = ["agent", "program", "working"];

const PREVIEW_LENGTH = 120;
const NOTIFICATION_BODY_LENGTH = 120;

const optionNotificationLabel = (option: InteractionOption): string | null => {
  if (option.label) return option.label;
  const key = IN_CHAT_OPTIONS.has(option.id) ? undefined : OPTION_LABEL_KEYS[option.id];
  return key ? t(key) : null;
};
const MESSAGE_TAIL_CAP = 500;
const MESSAGE_INITIAL_CAP = 100;


interface AttachmentBase {
  id: number;
  name: string;
}

export type Attachment =
  | (AttachmentBase & { file: LocalFile; path?: undefined })
  | (AttachmentBase & { path: string; file?: undefined });

interface Visit {
  sessionId: string | null;
  channel: string | null;
}

interface Outgoing extends QueuedMessage {
  upload: Upload | null;
  files: Attachment[];
  visit: Visit;
}

interface LostSend {
  item: QueuedMessage;
  row: ChatMessage;
}

interface LostSends {
  sends: LostSend[];
  notice: ChatMessage;
  after: string | null;
  visit: Visit;
}

const sameSend = (a: ChatMessage, b: ChatMessage): boolean => {
  const [one, other] = [userParts(a), userParts(b)];
  const names = (paths: string[]) => paths.map(fileNameOf).join("\n");
  return one.draft === other.draft && names(one.paths) === names(other.paths);
};

export type ComposerElement = PickedElement & { id: number };

export interface ForkOutcome {
  session: SessionInfo | null;
  status: number;
}

const NOT_FOUND = 404;

export interface ListedEntry
  extends Pick<SessionInfo, "activity" | "activitySince" | "awaiting" | "resident" | "kept" | "terminal"> {
  label: string;
}

export interface ChatOverrides {
  model: string;
  effort: string;
  ultracode: boolean | null;
  account: string;
  permissionMode: string;
  streaming: boolean | null;
  media: MediaChoice | null;
}

type SyncedField = "media" | "model" | "effort" | "ultracode" | "account" | "permissionMode";

export interface ChatLink {
  sessionId: string;
  projectKey: string;
}

export interface ChatPlace {
  environmentId: string | null;
  cwd: string;
  listProject: string | null;
  sessionId: string | null;
  projectKey: string | null;
  trashed: ChatLink | null;
}

export interface ChatContext extends Omit<ChatPlace, "listProject" | "trashed"> {
  tabId: string;
  listProject?: string | null;
  trashed?: ChatLink | null;
  color?: string | null;
  overrides?: ChatOverrides;
  agent?: string | null;
}

export class ChatState {
  onOverrides: ((patch: Partial<ChatOverrides>) => void) | null = null;
  readonly tabId: string;
  readonly agent: string | null;

  connection = $state<ConnectionState>("connecting");
  agentState = $state<AgentState | null>(null);
  agentStarted = $state(false);
  contextWindow = $state<number | null>(null);
  messages = $state<ChatMessage[]>([]);
  streaming = $state(false);
  compacting = $state(false);
  streamStatus = $state<string | null>(null);
  apiRetry = $state<ApiRetry | null>(null);
  activity = $state<string | null | undefined>(undefined);
  resident = $state(false);
  todos = $state<TodoItem[]>([]);
  contextTokens = $state<number | null>(null);
  promptCache = $state<PromptCache | null>(null);
  autoCompact = $state(true);
  readonly taskTools = new Map<string, string>();
  readonly #flows = new Map<string, WorkflowRun>();
  compactWindow = $state<number | null>(null);
  compactNoticeAnswered = $state(true);
  mediaBytes = $state<number | null>(null);
  calls = $state<LiveCalls>(NO_CALLS);
  scheduled = $state<ScheduledPrompt[]>([]);
  backgroundTasks = $state<BackgroundTask[]>([]);
  readonly backgroundToolIds = $derived(this.backgroundTasks.map((task) => task.id));

  environmentId = $state<string | null>(null);
  sessionId = $state<string | null>(null);
  projectKey = $state<string | null>(null);
  sessionColor = $state<string | null>(null);
  #folder = $state<Chosen<string> | null>(null);
  readonly cwd = $derived.by(() =>
    this.#folder && (this.sessionId || this.agent || this.#folder.under === this.#defaults)
      ? this.#folder.value
      : this.defaultCwd,
  );

  permissionMode = $state(DEFAULTS.permissionMode);
  model = $state(DEFAULTS.model);
  effort = $state(DEFAULTS.effort);
  ultracode = $state(false);
  account = $state(DEFAULTS.account);
  streamTokens = $state(true);
  serverVisibility = $state<Effective>({
    simple: false,
    steps: true,
    tokens: false,
    timings: false,
    thinking: "full",
    tool_use: "label",
    file_change: "full",
    hooks: "full",
    notices: "off",
    compact: "full",
  });

  get effectiveVisibility(): Effective {
    const local = settings.visibility;
    const server = this.serverVisibility;
    const simple = local.simple ?? server.simple;
    const merged = {
      simple,
      steps: local.steps ?? server.steps,
      tokens: local.tokens ?? server.tokens,
      timings: local.timings ?? server.timings,
      thinking: local.thinking ?? server.thinking,
      tool_use: local.tool_use ?? server.tool_use,
      file_change: local.file_change ?? server.file_change,
      hooks: local.hooks ?? server.hooks,
      notices: local.notices ?? server.notices,
      compact: local.compact ?? server.compact,
    };
    return simple ? { ...merged, thinking: "off", tool_use: "off", hooks: "off" } : merged;
  }

  get showThinking() {
    return this.effectiveVisibility.thinking;
  }

  get showToolUse() {
    return this.effectiveVisibility.tool_use;
  }

  get showFileChange() {
    return this.effectiveVisibility.file_change;
  }

  get showCompact() {
    return this.effectiveVisibility.compact;
  }

  permissionOverride = $state("");
  modelOverride = $state("");
  effortOverride = $state("");
  ultracodeOverride = $state<boolean | null>(null);
  accountOverride = $state("");
  switchingAccount = $state(false);
  streamingOverride = $state<boolean | null>(null);

  capabilities = $state<Capabilities | null>(null);
  capabilitiesReady = $state(false);
  #serverInfoRequest = 0;
  #serverInfoFresh = false;

  #chosenProject = $state<Chosen<string | null> | null>(null);
  viewOnly = $state.raw<TrashedSession | null>(null);
  #openingTrashed = $state.raw<ChatLink | null>(null);
  forkPending = $state.raw<PendingFork | null>(null);
  pendingCategoryId: string | null = null;
  draft = $state("");

  queue = $state<QueuedMessage[]>([]);
  #outbox = $state.raw<Outgoing[]>([]);
  #visit = $state.raw<Visit>({ sessionId: null, channel: null });
  #lost = $state.raw<LostSends[]>([]);
  readonly #lostHere = $derived(this.#lost.find((item) => item.visit === this.#visit) ?? null);
  readonly #pending = $derived([...this.queue, ...this.#outbox.filter((item) => item.visit === this.#visit)]);
  readonly uploading = $derived(this.#pending.some((item) => item.upload !== null));
  quickReply = $state(false);
  #frozen = $state<(HeldView & { messages: ChatMessage[]; lost: ChatMessage[]; earlier: boolean }) | null>(null);
  media = $state<MediaChoice | null>(null);
  attachments = $state<Attachment[]>([]);
  elements = $state<ComposerElement[]>([]);
  replyTo = $state<ReplyTarget | null>(null);
  seeking = $state<string | null>(null);
  readonly seekingDay = $derived(this.seeking === DAY_SEEK);
  #times = $state.raw<{ sessionId: string; times: number[] } | null>(null);
  oldestLoadedIndex = $state<number | null>(null);
  transcriptLoading = $state(false);
  transcriptPaging = $state(false);
  spot: ChatSpot | null = null;
  readonly expansion = new BlockExpansion();
  transcriptExhausted = $state(false);
  earlierCompaction = $state<string | null>(null);
  #segment: string | null = null;
  #pagingUntil: string | null = null;
  followBottom = $state(true);

  #sides = $state<Record<string, SideChat>>({});
  sideOpen = $state(false);
  sideFullscreen = $state(false);
  sideDraft = $state("");
  #sideAssistantId: number | null = null;

  rewindPoints = $state<RewindPoint[]>([]);
  rewindEarlier = $state<string | null>(null);
  rewindEarlierBusy = $state(false);
  rewindLoading = $state(false);
  rewindTarget = $state<RewindPoint | null>(null);
  rewindPreview = $state<RewindPreview | null>(null);
  rewindBusy = $state(false);
  rewindShortfall = $state<RewindPreview | null>(null);
  pendingInput = $state<string | null>(null);
  readonly shellHistory = $derived.by(() => [
    ...new Set(
      this.#sentTexts()
        .map((text) => shellRunOf(text.trim())?.command)
        .filter((command): command is string => !!command)
        .reverse(),
    ),
  ]);

  readonly untouched = $derived(
    this.sessionId === null &&
      this.viewOnly === null &&
      this.messages.length === 0 &&
      this.#lostHere === null &&
      this.#pending.length === 0 &&
      this.attachments.length === 0 &&
      this.elements.length === 0 &&
      this.draft.trim() === "",
  );

  readonly environment = $derived(backend.find(this.environmentId));

  get agentName(): string {
    return agents.find(this.environment, this.agent)?.name ?? this.agentState?.info?.title ?? this.agent ?? "";
  }

  get assistantName(): string {
    return this.agent ? this.agentName : t("CLAUDE");
  }

  get untitledName(): string {
    return this.agent ? this.agentName : t("APP_NAME");
  }

  get agentTitle(): string | null {
    const opening = this.listView.find((item) => item.role === "user")?.text.slice(0, PREVIEW_LENGTH);
    return this.agentState?.title || opening || null;
  }
  readonly defaultCwd = $derived(this.environment?.directory ?? "");
  readonly lockedProject = $derived(lockedProjectOf(this.environment));
  readonly #defaults = $derived(
    `${this.environment?.id ?? ""}\n${backend.directoryRevisionOf(this.environment)}`,
  );
  readonly list = $derived(chatListFor(this.environment));
  readonly listedId = $derived(this.forkPending?.id ?? this.sessionId);
  readonly listed = $derived(this.list?.sessions.find((session) => session.sessionId === this.listedId) ?? null);
  readonly listedEntry = $derived.by((): ListedEntry | null => {
    if (!this.sessionId) return null;
    if (!this.agent) {
      const listed = this.listed;
      return listed
        ? {
            activity: listed.activity,
            activitySince: listed.activitySince,
            awaiting: listed.awaiting,
            resident: listed.resident,
            kept: listed.kept,
            terminal: listed.terminal,
            label: sessionLabel(listed),
          }
        : null;
    }
    const profile = this.environment;
    const found = profile
      ? agentSessionsFor(profile, this.agent, this.historyFolder).sessions?.find((item) => item.sessionId === this.sessionId)
      : null;
    return found
      ? { activity: found.activity, activitySince: null, awaiting: null, resident: false, kept: false, terminal: found.terminal,label: sessionTitle(found) }
      : null;
  });
  readonly inTerminal = $derived(this.listedEntry?.terminal ?? false);
  readonly liveActivity = $derived(this.activity === undefined ? (this.listed?.activity ?? null) : this.activity);
  readonly shownActivity = $derived(this.inTerminal ? (this.listedEntry?.activity ?? null) : this.liveActivity);
  readonly listedRewind = $derived(this.list?.loading === false ? (this.listed?.rewind ?? null) : undefined);
  readonly busy = $derived(this.streaming || isBusyActivity(this.liveActivity));
  #rewindDismissed = $state<string | null>(null);
  readonly rewindNotice = $derived(
    !this.busy && !!this.listedRewind && this.listedRewind !== this.#rewindDismissed,
  );
  readonly historyUnavailable = $derived(this.list === null || serverStatus.unavailable);
  readonly historyLoading = $derived(
    this.list !== null && !serverStatus.unavailable && (this.list.loading || !this.list.settingsReady),
  );
  readonly chatOrder = $derived(this.list?.chatOrder ?? "auto");
  readonly defaultCategory = $derived(this.list?.defaultCategory ?? "");
  readonly trashEnabled = $derived(this.list?.trashEnabled ?? false);
  readonly #defaultProject = $derived.by(() =>
    this.agent ? projectKeyOf(this.cwd) : this.defaultCwd ? this.defaultProjectKey() : null,
  );
  readonly #listProject = $derived(
    this.#chosenProject?.under === this.#defaults ? (this.#chosenProject.value ?? "") : null,
  );
  readonly historyProject = $derived(
    this.lockedProject || (this.#listProject === null ? this.#defaultProject : this.#listProject || null),
  );
  readonly #trashed = $derived<ChatLink | null>(
    this.viewOnly
      ? { sessionId: this.viewOnly.sessionId, projectKey: this.viewOnly.projectKey }
      : this.#openingTrashed,
  );
  readonly place = $derived<ChatPlace>({
    environmentId: this.environmentId,
    cwd: this.cwd,
    listProject: this.#listProject,
    sessionId: this.sessionId,
    projectKey: this.projectKey,
    trashed: this.#trashed,
  });
  readonly historySessions = $derived(this.list?.sessionsOf(this.historyProject) ?? []);
  readonly #agentProjects = $derived.by((): ProjectInfo[] => {
    const profile = this.environment;
    if (!this.agent || !profile) return [];
    const known = new Set((this.list?.projects ?? []).map((item) => item.projectKey));
    return [this.cwd, ...agentFoldersOf(profile, this.agent)].flatMap((path) => {
      const projectKey = path ? projectKeyOf(path) : "";
      if (!projectKey || known.has(projectKey)) return [];
      known.add(projectKey);
      return [{ projectKey, path, name: null, customName: false, sessionCount: 0, lastActive: null }];
    });
  });
  readonly historyProjects = $derived.by(() => {
    const visible = this.list?.visibleProjects ?? [];
    const opened = this.historyProject;
    const kept =
      opened && !visible.some((item) => item.projectKey === opened)
        ? (this.list?.projects ?? []).filter((item) => item.projectKey === opened)
        : [];
    return this.withDefaultProject([...visible, ...kept, ...this.#agentProjects]);
  });
  readonly historyPath = $derived(this.#projectPath(this.historyProject));
  readonly historyFolder = $derived(this.historyPath ?? this.cwd);
  readonly contextProject = $derived.by(() => {
    if (this.lockedProject) return this.lockedProject;
    const listed = this.historyProjects.map((item) => item.projectKey);
    const candidates = [this.historyProject, this.workingProject, this.defaultProjectKey(this.historyProjects), this.projectKey];
    return candidates.find((key) => key !== null && listed.includes(key)) ?? listed[0] ?? null;
  });

  readonly allProjects = $derived(this.withDefaultProject([...(this.list?.projects ?? []), ...this.#agentProjects]));
  readonly workingProject = $derived(
    this.sessionId && this.projectKey
      ? this.projectKey
      : this.cwd
        ? (this.allProjects.find((item) => item.path === this.cwd)?.projectKey ?? projectKeyOf(this.cwd))
        : null,
  );
  readonly workingPath = $derived(
    this.allProjects.find((item) => item.projectKey === this.workingProject)?.path ?? this.cwd,
  );
  readonly link = $derived<ConnectionState>(
    serverStatus.link === "connected" ? this.connection : serverStatus.link,
  );
  readonly connected = $derived(this.connection === "connected");
  #everConnected = $state(false);
  readonly reconnecting = $derived(this.connection === "connecting" && this.#everConnected);
  switching = $state(false);
  arriving = $state(false);
  #arrival = 0;
  #switchStarted = false;
  #settling = $state<HeldView | null>(null);
  #snapshot = $derived(this.#frozen ?? this.#settling);
  readonly queueView = $derived(this.#snapshot?.queue ?? this.#pending);
  readonly backgroundView = $derived(this.#snapshot?.backgroundTasks ?? this.backgroundTasks);
  readonly todosView = $derived(this.#snapshot?.todos ?? this.todos);
  readonly callsView = $derived(this.#snapshot?.calls ?? this.calls);
  readonly scheduledView = $derived(this.#snapshot?.scheduled ?? this.scheduled);
  readonly contextView = $derived(this.#snapshot ? this.#snapshot.contextTokens : this.contextTokens);
  readonly cacheView = $derived(this.#snapshot ? this.#snapshot.promptCache : this.promptCache);
  readonly mediaView = $derived(this.#snapshot ? this.#snapshot.mediaBytes : this.mediaBytes);
  readonly streamingView = $derived(this.#snapshot ? this.#snapshot.streaming : this.streaming);
  readonly busyView = $derived(this.#snapshot ? this.#snapshot.busy : this.busy);
  readonly compactingView = $derived(this.#snapshot ? this.#snapshot.compacting : this.#compactingNow());
  readonly streamStatusView = $derived(this.#snapshot ? this.#snapshot.streamStatus : this.streamStatus);
  readonly apiRetryView = $derived(this.#snapshot ? this.#snapshot.apiRetry : this.apiRetry);
  readonly visibleQueue = $derived(this.queueView.filter((item) => !this.#silent.has(item.id)));
  readonly composerQueue = $derived(this.quickReply ? this.visibleQueue.filter((item) => this.#inOutbox(item)) : this.visibleQueue);

  readonly effectiveModel = $derived(this.modelOverride || this.model);
  readonly modelName = $derived(optionLabel(this.capabilities?.models, this.effectiveModel));
  readonly effectiveEffort = $derived(this.effortOverride || this.effort);
  readonly effectiveUltracode = $derived(this.ultracodeOverride ?? this.ultracode);
  readonly mediaModel = $derived(
    this.media ? (this.capabilities?.mediaModels[this.media.kind].find((item) => item.id === this.media?.model) ?? null) : null,
  );
  readonly takesAttachments = $derived(!this.media || !!this.mediaModel?.reference);
  readonly started = $derived(this.sessionId !== null || this.messages.length > 0 || this.#lostHere !== null);
  readonly effectiveAccount = $derived(this.accountOverride || this.account);
  readonly effectivePermissionMode = $derived(this.permissionOverride || this.permissionMode);
  readonly effectiveStreamTokens = $derived(this.streamingOverride ?? this.streamTokens);
  readonly loweredCompact = $derived.by(() => {
    if (this.agent || !this.autoCompact || this.compactWindow !== null || this.compactNoticeAnswered) return null;
    const model = this.capabilities?.models.find((item) => item.id === this.effectiveModel);
    if (!model?.contextWindow || !model.compactAt || model.compactSet) return null;
    return model.compactAt * 2 < model.contextWindow ? { at: model.compactAt, window: model.contextWindow } : null;
  });

  #http = createHttp(() => this.environment);
  #sessions = createSessionsApi(this.#http);
  #capabilities = createCapabilitiesApi(this.#http);
  #settings = createSettingsApi(this.#http);
  readonly claude = createClaudeApi(this.#http, () => this.environment);
  readonly accounts = createAccountsApi(this.#http);
  readonly shared = createSharedApi(this.#http);
  #socket = new ChatSocket(
    (side, parent, event, at, before) => this.#onEvent(side, parent, event, at, before),
    () => this.environment,
    () => (this.agent ? this.agentName : ""),
    () => this.tabId,
  );
  readonly mods = new ModSurface({
    render: (site, rid) => this.#socket.sendModRender(site, rid),
    act: (action, fields, rid) => this.#socket.sendModAction(action, fields, rid),
    answer: (id, answer) => this.#socket.sendModAnswer(id, answer),
    clientModule: (plugin, rid) => this.#socket.sendModClientModule(plugin, rid),
  });
  modsState = $state<"loading" | "off" | "needs_persistent" | "ready">("loading");
  #nextId = 1;
  #assistantId: number | null = null;
  #eventAt = Date.now();
  #shown = false;
  #eventBefore: string | null = null;
  #held: ChatMessage[] = [];
  #thinkingId: number | null = null;
  #outgoing = 0;
  #outgoingTag = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  #attachmentId = 0;
  #unsent = new Set<SyncedField>();
  #elementId = 0;
  #sent = new Set<string>();
  #unacked = new Set<string>();
  #silent = new Set<string>();
  #optimisticChipId: string | null = null;
  #optimisticMessageId: number | null = null;
  #shownChips = new Map<string, number>();
  #waitingRows = new Map<string, number>();
  #waitingNext = -1;
  #answering = false;
  #interrupting = false;
  #pendingTrim: ((list: ChatMessage[]) => ChatMessage[]) | null = null;
  #sentAway = new Map<string, Outgoing>();
  #opening = 0;
  #loads = 0;
  #openLoad: number | null = null;
  #reloads = 0;
  #earlierPrompts = $state<string[]>([]);
  #initial: SessionInfo | null = null;
  #initialConsumed = false;
  #transcriptOwner: string | null = null;
  #startedCwd = "";
  #attaching = false;
  #arrivingMods: ModState | null = null;

  constructor(context: ChatContext) {
    this.tabId = context.tabId;
    this.agent = context.agent ?? null;
    this.environmentId = context.environmentId;
    this.forkPending = pendingForks.of(context.sessionId);
    const opens =
      !this.forkPending && (!context.sessionId || this.opens(this.agent ? projectKeyOf(context.cwd ?? "") : context.projectKey));
    this.sessionId = opens ? context.sessionId : null;
    this.projectKey = opens ? context.projectKey : null;
    this.sessionColor = opens ? (context.color ?? null) : null;
    if (context.cwd && opens) this.#moveTo(context.cwd);
    this.#listUnder(context.listProject ?? null);
    this.#initial =
      this.sessionId && this.projectKey && !this.agent
        ? sessionInfo({
            sessionId: this.sessionId,
            projectKey: this.projectKey,
            path: context.cwd || null,
            color: context.color ?? null,
          })
        : null;
    this.transcriptLoading = this.#initial !== null || (this.agent !== null && this.sessionId !== null);
    this.#loadOverrides(context.overrides);
    this.#connect();
    if (context.trashed) void this.openTrashed(context.trashed.sessionId, context.trashed.projectKey);
    $effect(() => holdChatList(this.environment));
    $effect(() => {
      const foreign = !!this.sessionId && !!this.projectKey && !this.opens(this.projectKey);
      if (foreign) untrack(() => this.newSession());
    });
    $effect(() => {
      if (this.list?.settingsRevision) untrack(() => void this.refreshServerInfo());
    });
    let terminalWorking = false;
    $effect(() => {
      const working = !this.agent && this.inTerminal && isBusyActivity(this.listedEntry?.activity ?? null);
      const finished = terminalWorking && !working;
      terminalWorking = working;
      if (finished && settings.chatOpenMode !== "terminal") untrack(() => this.reloadTranscript());
    });
  }

  dispose() {
    this.#opening++;
    for (const item of this.#outbox) item.upload?.cancel();
    this.#socket.close();
    this.mods.reset();
  }

  reconnect() {
    this.#socket.close();
    this.#socket.resetResume();
    this.#connect();
  }

  selectEnvironment(id: string) {
    if (id === this.environmentId) return;
    this.#recall(this.#outbox);
    this.#recallLost();
    this.#lost = [];
    this.environmentId = id;
    this.#endSwitch();
    backend.select(id);
    this.#folder = null;
    this.#socket.close();
    this.connection = "disconnected";
    this.capabilitiesReady = false;
    this.viewOnly = null;
    this.#openingTrashed = null;
    this.sessionId = null;
    this.projectKey = null;
    this.sessionColor = null;
    this.streaming = false;
    this.#resetTranscript();
    this.#chosenProject = null;
    this.#connect();
  }

  follow(place: ChatPlace, overrides: ChatOverrides) {
    if (place.environmentId) this.selectEnvironment(place.environmentId);
    this.#listUnder(place.listProject);
    const moved = place.cwd !== this.cwd;
    if (moved) this.#moveTo(place.cwd);
    if (place.trashed) {
      if (this.#trashed?.sessionId !== place.trashed.sessionId) {
        void this.openTrashed(place.trashed.sessionId, place.trashed.projectKey);
      }
      return;
    }
    if (place.sessionId) {
      if (place.projectKey) this.restoreSession(place.sessionId, place.projectKey);
      return;
    }
    if (this.sessionId !== null || this.#trashed) this.newSession();
    else if (moved) this.#pushGeneration({ cwd: place.cwd });
    this.#followOverrides(overrides);
  }

  #followOverrides(next: ChatOverrides) {
    if (next.model !== this.modelOverride) this.setModel(next.model);
    if (next.effort !== this.effortOverride) this.setEffort(next.effort);
    if (next.ultracode !== this.ultracodeOverride) this.setUltracode(next.ultracode ?? this.ultracode);
    if (next.account !== this.accountOverride) this.setAccount(next.account);
    if (next.permissionMode !== this.permissionOverride) this.setPermissionMode(next.permissionMode);
    if (next.streaming !== this.streamingOverride) this.#storeStreaming(next.streaming);
    if (!this.started && !sameMedia(next.media, this.media)) this.setMedia(next.media);
  }

  #connect() {
    this.connection = "connecting";
    void this.#openSocket(++this.#opening);
  }

  async #openSocket(opening: number) {
    this.#serverInfoFresh = await this.refreshServerInfo(true);
    if (opening !== this.#opening) return;
    await this.#consumeInitialSession();
    if (opening !== this.#opening) return;
    this.#socket.connect();
  }

  async #consumeInitialSession() {
    if (this.#initialConsumed) return;
    const initial = this.#initial;
    if (!initial) {
      this.#initialConsumed = true;
      return;
    }
    if (await this.#loadSessionInto(initial)) this.#initialConsumed = true;
  }

  #loadOverrides(overrides?: ChatOverrides) {
    const profile = this.environment;
    this.accountOverride = overrides?.account ?? profile?.account ?? "";
    this.modelOverride = overrides?.model ?? profile?.model ?? "";
    this.effortOverride = overrides?.effort ?? profile?.effort ?? "";
    this.ultracodeOverride = overrides?.ultracode ?? profile?.ultracode ?? null;
    this.permissionOverride = overrides?.permissionMode ?? profile?.permissionMode ?? "";
    this.streamingOverride = overrides?.streaming ?? profile?.streaming ?? null;
    this.media = overrides?.media ?? null;
  }

  defaultProjectKey(projects: ProjectInfo[] = this.list?.projects ?? []): string | null {
    const directory = this.defaultCwd;
    if (!directory) return null;
    const target = projectKeyOf(directory);
    return projects.find((item) => item.projectKey === target || item.path === directory)?.projectKey ?? target;
  }

  #moveTo(path: string) {
    this.#folder = { value: path, under: this.#defaults };
  }

  chooseHistoryProject(projectKey: string | null) {
    this.#listUnder(projectKey ?? "");
  }

  #listUnder(listProject: string | null) {
    this.#chosenProject = listProject === null ? null : { value: listProject || null, under: this.#defaults };
  }

  withDefaultProject(projects: ProjectInfo[]): ProjectInfo[] {
    const directory = this.defaultCwd;
    if (!directory) return projects;
    const target = projectKeyOf(directory);
    if (projects.some((item) => item.projectKey === target || item.path === directory)) return projects;
    return [
      { projectKey: target, path: directory, name: null, customName: false, sessionCount: 0, lastActive: null },
      ...projects,
    ];
  }

  addAttachments(files: LocalFile[]) {
    this.attachments = [
      ...this.attachments,
      ...files.map((file) => ({
        id: this.#attachmentId++,
        file,
        name: file.name,
      })),
    ];
  }

  addSharedAttachments(files: Pick<SharedFile, "path" | "name">[]) {
    const known = new Set(this.attachments.map((item) => item.path));
    const fresh = files.filter((file) => !known.has(file.path));
    this.attachments = [
      ...this.attachments,
      ...fresh.map((file) => ({
        id: this.#attachmentId++,
        path: file.path,
        name: file.name,
      })),
    ];
  }

  #sharedAttachments(paths: string[]): Attachment[] {
    return paths.map((path) => ({ id: this.#attachmentId++, path, name: fileNameOf(path) }));
  }

  get uploadDir(): string {
    return this.workingProject ? `${this.workingProject}/${UPLOAD_DIR}` : UPLOAD_DIR;
  }

  uploadComponentFile(file: File, onProgress: (value: number) => void) {
    return uploadAttachment(file, onProgress, this.environment, `${this.uploadDir}/${file.name}`);
  }

  removeAttachment(id: number) {
    this.attachments = this.attachments.filter((item) => item.id !== id);
  }

  addElement(element: PickedElement) {
    this.elements = [...this.elements, { ...element, id: this.#elementId++ }];
  }

  removeElement(id: number) {
    this.elements = this.elements.filter((item) => item.id !== id);
  }

  replyToMessage(id: string, part: string | null = null) {
    this.replyTo = { id, part: part?.trim() || null, excerpt: this.replyExcerpt(id) };
  }

  clearReply() {
    this.replyTo = null;
  }

  replyExcerpt(id: string): ReplyExcerpt | null {
    const target = quotedRow(this.messages, id);
    return target ? excerptOf(target) : null;
  }

  seekTask(task: BackgroundTask): Promise<number | null> {
    const script = this.#scriptRunningAt(task.startedAt);
    return this.seek(task.id, (item) => holdsTool(item, task.id) || item === script, () => this.#loadedSince(task.startedAt));
  }

  #scriptRunningAt(at: number): ChatMessage | undefined {
    return this.messages.findLast(
      (item) =>
        item.role === "program" &&
        item.toolUseId !== null &&
        this.calls.running.includes(item.toolUseId) &&
        (item.timestamp ?? at) <= at,
    );
  }

  #loadedSince(at: number): boolean {
    const oldest = this.messages.find((item) => item.timestamp !== null)?.timestamp ?? null;
    return oldest !== null && oldest < at;
  }

  get #openTranscript(): { sessionId: string; project: string } | null {
    if (this.viewOnly) return { sessionId: this.viewOnly.sessionId, project: this.viewOnly.projectKey };
    const project = this.#projectKey();
    return this.sessionId && project ? { sessionId: this.sessionId, project } : null;
  }

  get times(): number[] {
    return this.#times && this.#times.sessionId === this.#openTranscript?.sessionId ? this.#times.times : NO_TIMES;
  }

  async loadTimes() {
    const open = this.#openTranscript;
    if (!open || this.agent) return;
    const times = await this.#sessions.times(open.sessionId, open.project, this.viewOnly !== null);
    if (this.#openTranscript?.sessionId === open.sessionId) this.#times = { sessionId: open.sessionId, times };
  }

  async seekDay(at: number): Promise<boolean> {
    const chat = this.#openTranscript?.sessionId;
    if (this.seekingDay) return false;
    const reached = () => this.messages.some((item) => item.timestamp !== null && dayIndex(item.timestamp) < dayIndex(at));
    await this.seek(DAY_SEEK, () => false, reached);
    return this.#openTranscript?.sessionId === chat;
  }

  async seek(
    id: string,
    matches: (item: ChatMessage) => boolean = (item) => quotedRow([item], id) !== null,
    covered: () => boolean = () => false,
  ): Promise<number | null> {
    this.seeking = id;
    try {
      for (;;) {
        const found = this.messages.find(matches);
        if (found) return found.id;
        if (covered()) return null;
        if (!this.transcriptExhausted) this.loadOlder(SEEK_PAGE);
        else if (this.earlierCompaction) this.loadEarlier(SEEK_PAGE);
        else return null;
        if (!this.transcriptPaging) return null;
        await new Promise<void>((done) => {
          const stop = $effect.root(() => {
            $effect(() => {
              if (this.transcriptPaging) return;
              queueMicrotask(() => stop());
              done();
            });
          });
        });
      }
    } finally {
      if (this.seeking === id) this.seeking = null;
    }
  }

  #sentTexts(): string[] {
    return [
      ...this.#earlierPrompts,
      ...this.messages.filter((item) => item.role === "user").map((item) => item.text),
      ...this.#pending.map((item) => item.text),
    ];
  }

  userHistory(): string[] {
    return this.#sentTexts()
      .map((text) => promptLine(withoutReplies(text).trim()))
      .reduce<string[]>((kept, text) => (text && text !== kept[kept.length - 1] ? [...kept, text] : kept), []);
  }

  get shellAvailable(): boolean {
    return !this.agent && !!this.workingPath;
  }

  get shellLocked(): boolean {
    return (this.capabilities?.gated ?? false) && securityKeys.unlocked(this.environment) !== true;
  }

  runShell(line: string) {
    const command = line.trim();
    if (command) this.send(shellInput(command));
  }

  submit(text: string) {
    this.#dispatch(text, (body) => this.sendPrompt(body));
  }

  submitText(text: string) {
    this.#dispatch(text, (body) => this.send(body));
  }

  get commands(): CommandOption[] {
    return (this.agent ? this.agentState?.commands : this.capabilities?.commands) ?? [];
  }

  #dispatch(text: string, deliver: (body: string) => void) {
    const command = commandIn(this.commands, text);
    if (!command) deliver(text);
    else if (command.kind === "prompt") this.send(text);
    else this.runCommand(command);
  }

  sendPrompt(text: string) {
    const typed = text.trim();
    const { attachments: files, elements, replyTo } = this;
    if (!typed && !elements.length && !files.length) return;
    this.attachments = [];
    this.elements = [];
    this.replyTo = null;
    const body = withReply(withElements(typed, elements), replyTo);
    if (files.some((item) => item.file)) void this.#sendUploading(body, files);
    else this.send(body, files.flatMap((item) => item.path ?? []));
  }

  async #sendUploading(text: string, files: Attachment[]) {
    const upload = new Upload(files, this.uploadDir, this.environment);
    const item = this.#hold(text, upload.paths, files, upload);
    const paths = await upload.run();
    if (upload.cancelled) return;
    if (paths === null) {
      floatNotice.tell(t("ACTION_FAILED"));
      this.#recall(this.#outbox.filter((other) => other.visit === item.visit));
      return;
    }
    this.#outbox = this.#outbox.map((other) => (other === item ? { ...item, attachments: paths, upload: null } : other));
    this.#flushOutbox();
  }

  #hold(text: string, attachments: string[], files: Attachment[], upload: Upload | null): Outgoing {
    const item = { id: this.#nextOutgoingId(), text, attachments, files, upload, quickReply: null, visit: this.#visit };
    this.#outbox = [...this.#outbox, item];
    return item;
  }

  #flushOutbox() {
    const waiting = new Set<Visit>();
    for (const item of this.#outbox) {
      if (waiting.has(item.visit)) continue;
      if (item.upload || !this.#handOver(item)) waiting.add(item.visit);
      else this.#outbox = this.#outbox.filter((other) => other !== item);
    }
  }

  #handOver(item: Outgoing): boolean {
    const { id, text, attachments, visit } = item;
    if (visit === this.#visit) {
      if (this.connection !== "connected" || this.switching || this.#lossUnsure) return false;
      this.#deliver(id, text, attachments);
      return true;
    }
    if (!this.#socket.sendPrompt(text, attachments, id, visit.channel)) return false;
    this.#sentAway.set(id, { ...item, files: this.#sharedAttachments(attachments) });
    this.#sentHere();
    return true;
  }

  #recall(items: Outgoing[]) {
    if (!items.length) return;
    for (const item of items) item.upload?.cancel();
    this.#outbox = this.#outbox.filter((item) => !items.includes(item));
    const typed = this.pendingInput ?? this.draft;
    this.attachments = [...items.flatMap((item) => item.files), ...this.attachments];
    this.pendingInput = [...items.map((item) => this.#restored(item.text)), typed].filter((text) => text.trim()).join("\n\n");
  }

  #visitChat(sessionId: string | null) {
    const left = this.#visit;
    left.sessionId = this.sessionId;
    left.channel = this.#socket.channel;
    if (left.channel === null) this.#recall(this.#outbox.filter((item) => item.visit === left));
    if (left.sessionId === null) this.#recallLost();
    const known = sessionId === null ? undefined : [...this.#outbox, ...this.#lost].find((item) => item.visit.sessionId === sessionId);
    this.#visit = known?.visit ?? { sessionId, channel: null };
  }

  #nextOutgoingId(): string {
    return `q${this.#outgoingTag}-${this.#outgoing++}`;
  }

  send(text: string, attachments: string[] = []) {
    const body = text.trim();
    if (!body && !attachments.length) return;
    if (this.#lossUnsure || this.#outbox.some((item) => item.visit === this.#visit)) {
      this.#hold(body, attachments, this.#sharedAttachments(attachments), null);
    } else {
      this.#deliver(this.#nextOutgoingId(), body, attachments);
    }
  }

  get #lossUnsure(): boolean {
    return this.#lostHere !== null && (this.connection !== "connected" || this.#attaching);
  }

  #setLostAside() {
    const cut = this.queue.filter((item) => this.#unacked.has(item.id));
    const shown = cut.some((item) => item.id === this.#optimisticChipId)
      ? this.messages.find((row) => row.id === this.#optimisticMessageId)
      : undefined;
    if (!shown) {
      for (const { id } of cut) {
        this.#sent.delete(id);
        this.#unacked.delete(id);
      }
      return;
    }
    const sends = cut.map((item) => {
      const row = item.id === this.#optimisticChipId ? shown : this.#sentRow(item.text, item.attachments);
      return { item, row: { ...row, sendStatus: "lost" as const } };
    });
    this.messages = this.messages.filter((row) => row !== shown);
    this.#forgetQueued(...cut.map((item) => item.id));
    const notice = this.#fromEvent("api_error", { text: t("SEND_LOST"), result: "warning", resume: "resend" });
    const after = this.messages.findLast((row) => row.role === "user" && row.uuid)?.uuid ?? null;
    this.#lost = [...this.#lost, { sends, notice, after, visit: this.#visit }];
  }

  #keepLost(lost: LostSends, sends: LostSend[]) {
    this.#lost = this.#lost.flatMap((item) => (item !== lost ? [item] : sends.length ? [{ ...item, sends }] : []));
  }

  #takeLost(ids: string[]): LostSend[] {
    const lost = this.#lostHere;
    const taken = lost?.sends.filter(({ item }) => ids.includes(item.id)) ?? [];
    if (lost && taken.length) this.#keepLost(lost, lost.sends.filter((send) => !taken.includes(send)));
    return taken;
  }

  #requeueLost(ids: string[]) {
    for (const { item } of this.#takeLost(ids)) {
      this.queue = [...this.queue, item];
      this.#sent.add(item.id);
    }
  }

  #restoreLost(ids: string[]) {
    for (const { item, row } of this.#takeLost(ids)) {
      this.queue = [...this.queue, item];
      this.#sent.add(item.id);
      this.#silent.add(item.id);
      this.#append({ ...row, sendStatus: "sent" });
      if (this.#optimisticChipId !== null) {
        this.#shownChips.set(item.id, row.id);
      } else {
        this.#optimisticChipId = item.id;
        this.#optimisticMessageId = row.id;
      }
    }
  }

  #dropArrived(rows: ChatMessage[]) {
    const lost = this.#lostHere;
    if (!lost) return;
    const known = lost.after === null ? -1 : rows.findIndex((row) => row.uuid === lost.after);
    const arrived = rows.slice(known + 1).filter((row) => row.role === "user");
    const missing = lost.sends.filter(({ row }) => {
      const at = arrived.findIndex((other) => sameSend(other, row));
      if (at >= 0) arrived.splice(at, 1);
      return at < 0;
    });
    this.#keepLost(lost, missing);
  }

  #recallLost() {
    const lost = this.#lostHere;
    if (!lost) return;
    this.#keepLost(lost, []);
    this.#recall(
      lost.sends.map(({ item }) => ({ ...item, upload: null, files: this.#sharedAttachments(item.attachments), visit: lost.visit })),
    );
  }

  #leaveLost() {
    const lost = this.#lostHere;
    if (!lost) return;
    this.#keepLost(lost, []);
    this.messages = [...this.messages, ...lost.sends.map(({ row }) => row), { ...lost.notice, resume: null }];
  }

  resendLost() {
    const lost = this.#lostHere;
    if (!lost || this.#lossUnsure) return;
    this.#keepLost(lost, []);
    for (const { item, row } of lost.sends) this.#deliver(item.id, item.text, item.attachments, row);
  }

  #deliver(id: string, body: string, attachments: string[], row: ChatMessage | null = null) {
    this.#leaveLost();
    const opens = !this.#turnOpen;
    if (opens) {
      this.#sent.clear();
      this.#unacked.clear();
      this.#optimisticChipId = null;
      this.#optimisticMessageId = null;
      this.#shownChips.clear();
      this.queue = [];
    }

    const silent = opens && !this.queue.length && !this.#sent.size;
    const atOnce = this.#takenAtOnce(body);
    if (silent || atOnce) this.#silent.add(id);
    this.queue = [...this.queue, { id, text: body, attachments, upload: null, quickReply: null }];

    if (silent) {
      const compacting = compacts(body);
      const sent = row ?? this.#sentRow(body, attachments);
      this.#breakStream();
      this.#openTurn(compacting);
      if (!compacting) this.#showSent(id, sent);
    } else if (atOnce) {
      this.#breakStream();
      this.#showSent(id, row ?? this.#sentRow(body, attachments));
    }
    this.#describeAgent();
    this.#pumpQueue();
  }

  get #turnOpen(): boolean {
    return this.streaming || isBusyActivity(this.activity ?? null);
  }

  get #resting(): boolean {
    return this.#turnOpen && this.streamStatus === WAITING_STATUS && !this.#answering;
  }

  #openTurn(compacting: boolean) {
    if (this.streaming) return;
    this.#capFromTail(MESSAGE_INITIAL_CAP);
    this.streaming = true;
    this.compacting = compacting;
    this.streamStatus = null;
  }

  #waitsForNothing(text: string): boolean {
    return (this.#resting || this.activity === BACKGROUND_ACTIVITY) && shellRunOf(text) === null;
  }

  #takenAtOnce(text: string): boolean {
    return (
      this.#waitsForNothing(text) &&
      this.connection === "connected" &&
      !this.queue.length &&
      this.#optimisticChipId === null &&
      !compacts(text) &&
      commandIn(this.commands, text) === null
    );
  }

  #sentRow(text: string, attachments: string[]): ChatMessage {
    return newMessage(this.#nextId++, "user", {
      text,
      attachments: attachments.length ? attachments : null,
      replies: this.#excerptsIn(text),
    });
  }

  #showSent(id: string, row: ChatMessage) {
    this.#append({ ...row, sendStatus: "sent", timestamp: Date.now() });
    this.#optimisticChipId = id;
    this.#optimisticMessageId = row.id;
  }

  #describeAgent() {
    if (this.agent) this.#socket.describe(this.agentTitle ?? "");
  }

  removeQueued(id: string) {
    const held = this.#outbox.find((item) => item.id === id);
    if (held) {
      held.upload?.cancel();
      this.#outbox = this.#outbox.filter((item) => item !== held);
      this.#flushOutbox();
      return;
    }
    if (this.#sent.has(id)) this.#socket.sendUnqueue(id);
    this.#forgetQueued(id);
  }

  canSendNow(id: string): boolean {
    return !this.agent && this.busy && this.#sent.has(id);
  }

  sendQueuedNow(id: string) {
    if (this.canSendNow(id)) this.#socket.sendNow(id);
  }

  #forgetQueued(...ids: string[]) {
    if (!ids.length) return;
    if (this.#optimisticChipId !== null && ids.includes(this.#optimisticChipId)) {
      this.#optimisticChipId = null;
      this.#optimisticMessageId = null;
    }
    this.queue = this.queue.filter((item) => !ids.includes(item.id));
    for (const id of ids) {
      this.#sent.delete(id);
      this.#unacked.delete(id);
      this.#silent.delete(id);
      this.#waitingRows.delete(id);
    }
  }

  #refuseShell(id: string) {
    if (this.#refusePrompt(id)) securityKeys.judge(this.environment, securityKeys.keyFor(this.environment), false);
  }

  #unshowOptimistic(id: string): boolean {
    if (this.#optimisticChipId !== id) return false;
    const messageId = this.#optimisticMessageId;
    this.messages = this.messages.filter((message) => message.id !== messageId);
    this.#optimisticChipId = null;
    this.#optimisticMessageId = null;
    this.#silent.delete(id);
    this.queue = [...this.queue];
    return true;
  }

  #refusePrompt(id: string) {
    const item = this.queue.find((queued) => queued.id === id);
    if (!item) return false;
    if (this.#unshowOptimistic(id)) this.streaming = false;
    this.#forgetQueued(id);
    this.pendingInput = promptLine(item.text);
    return true;
  }

  #pendingShellAt(): number {
    return this.messages.findLastIndex(
      (item) => item.role === "user" && (item.shell ?? shellRunOf(item.text))?.code === null,
    );
  }

  #onShellOutput(stream: "stdout" | "stderr", text: string) {
    const at = this.#pendingShellAt();
    const row = this.messages[at];
    const run = row ? (row.shell ?? shellRunOf(row.text)) : null;
    if (!run) return;
    this.messages = this.messages.map((item, index) =>
      index === at ? { ...item, shell: { ...run, [stream]: run[stream] + text } } : item,
    );
  }

  #onShellExit(prompt: string) {
    const at = this.#pendingShellAt();
    if (at < 0) return;
    this.messages = this.messages.map((item, index) => (index === at ? { ...item, text: prompt, shell: null } : item));
  }

  interrupt() {
    if (!this.busy) {
      this.#recall(this.#outbox.filter((item) => item.visit === this.#visit));
      return;
    }
    this.#interrupting = true;
    this.streamStatus = null;
    this.#socket.sendInterrupt();
  }

  stopTask(id: string) {
    this.#socket.sendStopTask(id);
  }

  async cancelScheduled(id: string) {
    if (this.sessionId && !(await this.#sessions.cancelScheduled(this.sessionId, id))) floatNotice.tell(t("ACTION_FAILED"));
  }

  get #sideKey(): string {
    return this.sessionId ?? "";
  }

  get #sideTarget(): string {
    return Object.keys(this.#sides).find((key) => this.#sides[key].streaming) ?? this.#sideKey;
  }

  get sideMessages(): ChatMessage[] {
    return this.#sides[this.#sideKey]?.messages ?? [];
  }

  get sideStreaming(): boolean {
    return this.#sides[this.#sideKey]?.streaming ?? false;
  }

  #patchSide(key: string, patch: Partial<SideChat>) {
    const current = this.#sides[key];
    if (!current) return;
    this.#sides = { ...this.#sides, [key]: { ...current, ...patch } };
  }

  #promoteSide(sessionId: string | null) {
    const pending = this.#sides[""];
    if (!sessionId || !pending) return;
    const { "": _dropped, ...rest } = this.#sides;
    this.#sides = { ...rest, [sessionId]: pending };
  }

  #dropUnborn() {
    const sessionId = this.sessionId;
    if (!sessionId || !this.list?.isLocal(sessionId)) return;
    if (this.messages.some((item) => item.role === "assistant" && item.text.trim())) return;
    this.list.removeSession(sessionId);
  }

  #bindSession(sessionId: string | null) {
    if (!sessionId) return;
    const born = this.sessionId === null;
    if (this.agent) {
      this.sessionId = sessionId;
      if (born) this.#claimPendingCategory(sessionId);
      return;
    }
    const list = this.list;
    if (list && !list.sessions.some((item) => item.sessionId === sessionId)) {
      list.upsertSession(
        sessionInfo({
          sessionId,
          projectKey: this.projectKey,
          path: this.cwd,
          lastActive: Date.now() / MILLIS_PER_SECOND,
          preview: this.messages.find((item) => item.role === "user")?.text.slice(0, PREVIEW_LENGTH) ?? null,
          color: this.sessionColor,
        }),
        true,
      );
    }
    this.sessionId = sessionId;
    this.mods.nameTranscript(sessionId);
    if (born) this.#claimPendingCategory(sessionId);
    this.#promoteSide(sessionId);
  }

  #claimPendingCategory(sessionId: string | null) {
    const wanted = this.pendingCategoryId || this.defaultCategory;
    this.pendingCategoryId = null;
    if (!sessionId) return;
    const owner = this.categoriesFor(projectKeyOf(this.cwd));
    const categoryId = owner.some((item) => item.id === wanted) ? wanted : null;
    if (this.agent) void createAgentsApi(() => this.environment).place(this.agent, sessionId, categoryId, 0);
    else void this.placeSession(sessionId, categoryId, 0);
  }

  openSideChat() {
    const key = this.#sideKey;
    if (!this.#sides[key]) this.#sides = { ...this.#sides, [key]: { messages: [], sessionId: null, streaming: false } };
    this.sideOpen = true;
  }

  closeSideChat() {
    this.sideOpen = false;
    this.sideFullscreen = false;
  }

  setSideFullscreen(value: boolean) {
    this.sideFullscreen = value;
  }

  clearSideChat() {
    this.stopSide();
    this.#sideAssistantId = null;
    this.#socket.forgetSide();
    this.#sides = { ...this.#sides, [this.#sideKey]: { messages: [], sessionId: null, streaming: false } };
    this.sideOpen = true;
  }

  sendSideQuestion(text: string) {
    const body = text.trim();
    const key = this.#sideKey;
    const side = this.#sides[key] ?? { messages: [], sessionId: null, streaming: false };
    if (!body || side.streaming) return;
    this.#sideAssistantId = null;
    this.#sides = {
      ...this.#sides,
      [key]: {
        ...side,
        messages: [...side.messages, newMessage(this.#nextId++, "user", { text: body, timestamp: null })],
        streaming: true,
      },
    };
    this.#socket.sendAsk(body, side.sessionId, sideHistory(side.messages));
  }

  stopSide() {
    if (Object.values(this.#sides).some((side) => side.streaming)) this.#socket.sendInterrupt("side");
  }

  #onSideEvent(event: ServerEvent) {
    const key = this.#sideTarget;
    const side = this.#sides[key];
    if (!side) return;
    switch (event.type) {
      case "ask_working":
        if (side.messages.at(-1)?.role !== "working") {
          this.#sideAssistantId = null;
          this.#patchSide(key, { messages: [...side.messages, newMessage(this.#nextId++, "working", { timestamp: null })] });
        }
        break;
      case "ask_text": {
        const current = this.#sideAssistantId;
        if (current === null) {
          const id = this.#nextId++;
          this.#sideAssistantId = id;
          this.#patchSide(key, { messages: [...side.messages, newMessage(id, "assistant", { text: event.text, timestamp: null })] });
        } else {
          this.#patchSide(key, {
            messages: side.messages.map((item) => (item.id === current ? { ...item, text: item.text + event.text } : item)),
          });
        }
        break;
      }
      case "ask_session":
        this.#patchSide(key, { sessionId: event.sessionId });
        break;
      case "component":
        this.#sideAssistantId = null;
        this.#patchSide(key, {
          messages: [
            ...side.messages,
            newMessage(this.#nextId++, "interaction", {
              timestamp: null,
              ephemeral: true,
              interaction: shownComponent(event),
            }),
          ],
        });
        break;
      case "usage":
        this.#sideAssistantId = null;
        this.#patchSide(key, {
          messages: [
            ...side.messages,
            newMessage(this.#nextId++, "usage", { timestamp: null, ephemeral: true, usage: event.usage }),
          ],
        });
        break;
      case "interaction_request":
        this.#sideAssistantId = null;
        if (!side.messages.some((item) => item.interaction?.requestId === event.requestId)) {
          this.#patchSide(key, { messages: [
            ...side.messages.filter(
              (item) => !(item.role === "tool" && item.toolUseId === event.toolUseId),
            ),
            newMessage(this.#nextId++, "interaction", {
              text: event.input ?? "",
              timestamp: null,
              toolName: event.toolName,
              toolUseId: event.toolUseId,
              interaction: { ...requestedInteraction(event), mod: null },
            }),
          ] });
        }
        break;
      case "interrupted":
        this.#sideAssistantId = null;
        this.#patchSide(key, {
          streaming: false,
          messages: [
            ...side.messages.filter(
              (item) => !(item.role === "interaction" && item.interaction && isPending(item.interaction)),
            ),
            newMessage(this.#nextId++, "interrupted", { timestamp: null }),
          ],
        });
        break;
      case "api_error":
        this.#sideAssistantId = null;
        this.#patchSide(key, {
          messages: [
            ...side.messages,
            newMessage(this.#nextId++, "api_error", { text: failureText(event), result: event.severity, timestamp: null }),
          ],
        });
        break;
      case "done":
      case "error":
        this.#sideAssistantId = null;
        this.#patchSide(key, { streaming: false });
        break;
    }
  }

  newSession() {
    this.#visitChat(null);
    this.#initialConsumed = true;
    this.#loads++;
    this.#endSwitch();
    this.viewOnly = null;
    this.#openingTrashed = null;
    this.forkPending = null;
    this.pendingCategoryId = null;
    this.sessionId = null;
    this.projectKey = null;
    this.sessionColor = null;
    this.#resetTranscript();
    this.streaming = false;
    this.compacting = false;
    this.activity = undefined;
    this.resident = false;
    this.streamStatus = null;
    this.#socket.resetResume();
    this.#startSession(null);
  }

  opens(projectKey: string | null): boolean {
    return openableIn(this.environment, projectKey);
  }

  openSession(session: SessionInfo) {
    const fork = pendingForks.of(session.sessionId);
    if (fork) {
      if (this.sessionId !== null || this.#trashed) this.newSession();
      this.forkPending = fork;
    } else if (this.opens(session.projectKey)) void this.#openSession(session);
  }

  #refuseAway(id: string) {
    const item = this.#sentAway.get(id);
    if (!item) return;
    this.#sentAway.delete(id);
    this.#recall([item]);
  }

  startAgentSession(cwd: string) {
    this.#moveTo(cwd);
    this.#chosenProject = null;
    this.newSession();
  }

  openAgentSession(sessionId: string, cwd: string) {
    if (sessionId === this.sessionId || !this.opens(projectKeyOf(cwd))) return;
    this.#visitChat(sessionId);
    this.#moveTo(cwd);
    this.#socket.resetResume();
    this.#resetTranscript();
    this.sessionId = sessionId;
    this.streaming = false;
    this.compacting = false;
    this.activity = undefined;
    this.streamStatus = null;
    this.transcriptLoading = true;
    this.#startSession(sessionId);
  }

  setAgentOption(id: string, value: string | boolean) {
    this.#socket.sendSetOption(id, value);
  }

  agentLogin(method: string) {
    this.#socket.sendAgentLogin(method);
  }

  agentLoginCancel() {
    this.#socket.sendAgentLoginCancel();
  }

  agentLogout() {
    this.#socket.sendAgentLogout();
  }

  agentRetry() {
    this.#socket.sendAgentRetry();
  }

  get view(): ChatMessage[] {
    return this.#frozen?.messages ?? this.messages;
  }

  get earlierOffered(): boolean {
    return this.#frozen?.earlier ?? (this.transcriptExhausted && this.earlierCompaction !== null);
  }

  get listView(): ChatMessage[] {
    const waiting = this.quickReply && !this.#frozen ? this.visibleQueue.filter((item) => !this.#inOutbox(item)) : [];
    const lost = this.#frozen?.lost ?? this.#lostRows;
    return waiting.length || lost.length ? [...this.view, ...waiting.map((item) => this.#waitingRow(item)), ...lost] : this.view;
  }

  get #lostRows(): ChatMessage[] {
    const lost = this.#lostHere;
    return lost ? [...lost.sends.map(({ row }) => row), lost.notice] : [];
  }

  #inOutbox(item: QueuedMessage): boolean {
    return this.#outbox.some((other) => other.id === item.id);
  }

  #waitingRow(item: QueuedMessage): ChatMessage {
    let id = this.#waitingRows.get(item.id);
    if (id === undefined) {
      id = this.#waitingNext--;
      this.#waitingRows.set(item.id, id);
    }
    return newMessage(id, "user", {
      text: item.text,
      attachments: item.attachments.length ? item.attachments.map(sharedPath) : null,
      timestamp: null,
      quickReply: item.quickReply,
      queued: item.id,
    });
  }

  #heldView(): HeldView {
    return {
      queue: this.#pending,
      contextTokens: this.contextTokens,
      promptCache: this.promptCache,
      mediaBytes: this.mediaBytes,
      backgroundTasks: this.backgroundTasks,
      todos: this.todos,
      calls: this.calls,
      scheduled: this.scheduled,
      streaming: this.streaming,
      busy: this.busy,
      compacting: this.#compactingNow(),
      streamStatus: this.streamStatus,
      apiRetry: this.apiRetry,
    };
  }

  #compactingNow(): boolean {
    return this.compacting || this.liveActivity === COMPACTING_ACTIVITY;
  }

  #freeze() {
    const loaded = this.sessionId !== null && this.#transcriptOwner === this.sessionId;
    if (this.#frozen === null && (loaded || this.messages.length)) {
      this.#frozen = {
        messages: $state.snapshot(this.messages),
        lost: this.#lostRows,
        earlier: this.earlierOffered,
        ...this.#heldView(),
      };
    }
  }

  #thaw() {
    if (this.#frozen !== null) this.mods.showTranscript(this.sessionId);
    this.#frozen = null;
  }

  async #openSession(session: SessionInfo) {
    const again = session.sessionId === this.sessionId && (this.#transcriptOwner ?? session.sessionId) === session.sessionId;
    if (session.sessionId !== this.sessionId) this.#visitChat(session.sessionId);
    this.#initialConsumed = true;
    this.#socket.resetResume();
    this.#freeze();
    this.viewOnly = null;
    this.#openingTrashed = null;
    this.forkPending = null;
    this.pendingCategoryId = null;
    if (session.sessionId !== this.sessionId) {
      this.#beginSwitch();
      this.sessionId = session.sessionId;
      this.projectKey = session.projectKey ?? this.projectKey;
      this.sessionColor = session.color;
      this.todos = [];
      this.queue = [];
      this.compacting = false;
      this.activity = undefined;
      this.resident = false;
      this.streamStatus = null;
      this.transcriptLoading = this.messages.length === 0;
      this.transcriptPaging = false;
    }
    const openLoad = (this.#openLoad = this.#loads + 1);
    const loaded = await this.#loadSessionInto(session, again);
    if (this.#openLoad === openLoad) this.#openLoad = null;
    if (loaded === null || session.sessionId !== this.sessionId) return;
    if (!loaded) this.#missTranscript(again);
    this.#startSession(session.sessionId);
  }

  #missTranscript(again: boolean) {
    this.#transcriptOwner = null;
    if (again) return;
    this.messages = [];
    this.#held = [];
    this.#setPaging(null, false, null, null);
  }

  restoreSession(sessionId: string, projectKey: string) {
    if (this.sessionId === sessionId) return;
    this.openSession(this.#knownSession(sessionId, projectKey));
  }

  #knownSession(sessionId: string, projectKey: string): SessionInfo {
    return this.list?.sessions.find((item) => item.sessionId === sessionId) ?? sessionInfo({ sessionId, projectKey, path: null });
  }

  loadOlder(limit = HISTORY_PAGE) {
    const before = this.oldestLoadedIndex;
    if (before === null || this.transcriptExhausted) return;
    this.#requestPage(before, this.#segment, limit);
  }

  loadEarlier(limit = HISTORY_PAGE) {
    if (this.transcriptExhausted && this.earlierCompaction) this.#requestPage(null, this.earlierCompaction, limit);
  }

  #requestPage(before: number | null, until: string | null, limit: number) {
    if (this.transcriptLoading || this.transcriptPaging) return;
    if (this.viewOnly) {
      void this.#loadOlderViewOnly(this.viewOnly, before, until, limit);
      return;
    }
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    if (!sessionId || !project) return;
    this.#pagingUntil = until;
    this.transcriptPaging = this.#socket.sendLoadHistory(sessionId, project, before, limit, until);
  }

  #setPaging(oldest: number | null, exhausted: boolean, earlier: string | null, segment: string | null) {
    this.oldestLoadedIndex = oldest;
    this.transcriptExhausted = exhausted;
    this.earlierCompaction = earlier;
    this.#segment = segment;
  }

  #prependPage(
    page: Pick<MessagesPage, "items" | "startIndex" | "hasMore" | "earlier" | "earlierPrompts">,
    until: string | null,
    sessionId: string,
    projectKey: string | null,
  ) {
    const prepended = this.#rowsOf(page.items, sessionId, projectKey, until);
    const kept = until === null && prepended.some((item) => item.role === "compact") ? withoutLiveCompact(this.messages) : this.messages;
    this.messages = [...prepended, ...kept];
    this.#earlierPrompts = page.earlierPrompts;
    this.#setPaging(page.startIndex, !page.hasMore, page.earlier, until);
  }

  #abandonPage() {
    if (!this.viewOnly) this.transcriptPaging = false;
  }

  async #loadOlderViewOnly(item: TrashedSession, before: number | null, until: string | null, limit: number) {
    this.transcriptPaging = true;
    const page = await this.#sessions.messages(
      item.sessionId,
      item.projectKey,
      limit,
      before,
      settings.visibility,
      true,
      until,
    );
    if (this.viewOnly !== item) return;
    this.transcriptPaging = false;
    if (page) this.#prependPage(page, until, item.sessionId, item.projectKey);
  }

  setActivePage(requestId: string, index: number) {
    this.#updateInteraction(requestId, (data) =>
      data.submitted || data.activePage === index ? data : { ...data, activePage: index },
    );
  }

  setComponentValue(requestId: string, id: string, value: string) {
    this.#updateInteraction(requestId, (current) => ({ ...current, values: { ...current.values, [id]: value } }));
  }

  toggleComponentOption(requestId: string, id: string, value: string, multiple: boolean) {
    this.#updateInteraction(requestId, (current) => {
      const picked = (current.values[id] ?? "").split(VALUE_SEPARATOR).filter(Boolean);
      let next: string;
      if (!multiple) {
        next = picked[0] === value ? "" : value;
      } else {
        next = (picked.includes(value) ? picked.filter((item) => item !== value) : [...picked, value]).join(
          VALUE_SEPARATOR,
        );
      }
      return { ...current, values: { ...current.values, [id]: next } };
    });
  }

  submitComponent(requestId: string, action: string | null = null) {
    const data = this.#findInteraction(requestId);
    if (!data || data.submitted) return;
    const values = { ...data.values };
    const actionId = data.blocks.find((element) => element.type === "buttons")?.id;
    if (action && actionId) values[actionId] = action;
    this.#socket.sendComponentResponse(requestId, componentValues(data.blocks, values));
    this.#updateInteraction(requestId, (current) => ({ ...current, submitted: true, values }));
  }

  declineQuestions(requestId: string, dismissedBy: "button" | "close" = "close") {
    const data = this.#findInteraction(requestId);
    if (!data || data.submitted) return;
    this.#socket.sendQuestionsChat(requestId, dismissedBy);
    this.#updateInteraction(requestId, (current) => ({
      ...current,
      submitted: true,
      declined: true,
      dismissedBy,
    }));
  }

  async findingChange(call: string, index: number): Promise<FileChange | null> {
    const project = this.#projectKey();
    return this.sessionId && project ? this.#sessions.findingChange(this.sessionId, project, call, index) : null;
  }

  async loadRewindPoints() {
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    if (!sessionId || !project) return;
    this.rewindLoading = true;
    const loaded = await this.#sessions.checkpoints(sessionId, project);
    this.rewindPoints = loaded.points;
    this.rewindEarlier = loaded.earlier;
    this.rewindLoading = false;
  }

  async loadEarlierRewindPoints() {
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    const until = this.rewindEarlier;
    if (!sessionId || !project || !until || this.rewindEarlierBusy) return;
    this.rewindEarlierBusy = true;
    const loaded = await this.#sessions.checkpoints(sessionId, project, until);
    if (this.rewindEarlier === until) {
      this.rewindPoints = [...loaded.points, ...this.rewindPoints];
      this.rewindEarlier = loaded.earlier;
    }
    this.rewindEarlierBusy = false;
  }

  async selectRewindPoint(point: RewindPoint) {
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    if (!sessionId || !project) return;
    this.rewindTarget = point;
    this.rewindPreview = null;
    if (point.forkOnly) return;
    const preview = await this.#sessions.rewindPreview(sessionId, project, point.id);
    if (this.rewindTarget?.id === point.id) this.rewindPreview = preview;
  }

  clearRewindTarget() {
    this.rewindTarget = null;
    this.rewindPreview = null;
  }

  dismissRewind() {
    this.clearRewindTarget();
    this.rewindPoints = [];
    this.rewindEarlier = null;
  }

  async rewind(mode: "both" | "conversation"): Promise<boolean> {
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    const point = this.rewindTarget;
    if (!sessionId || !project || !point || this.rewindBusy) return false;
    this.rewindBusy = true;
    const seen = this.#rewindSeen;
    this.#rewindSeen = { sessionId, anchor: point.rewindId };
    const result = await this.#sessions.rewind(sessionId, project, point, mode);
    if (!result) {
      this.#rewindSeen = seen;
      this.rewindBusy = false;
      return false;
    }
    await this.#reloadConversation();
    this.rewindTarget = null;
    this.rewindPreview = null;
    this.rewindShortfall = result.error || result.skippedLinks || result.skippedForFailedBackup ? result : null;
    this.rewindBusy = false;
    this.restoreComposer(point.text);
    return true;
  }

  hideRewindNotice() {
    this.#rewindDismissed = this.listedRewind ?? null;
  }

  async cancelRewind(): Promise<boolean> {
    const sessionId = this.sessionId;
    if (!sessionId || this.rewindBusy) return false;
    this.rewindBusy = true;
    const done = await this.#sessions.cancelRewind(sessionId);
    if (done) {
      this.#rewindSeen = { sessionId, anchor: null };
      await this.#reloadConversation({ keepLive: this.streaming });
    }
    this.rewindBusy = false;
    return done;
  }

  async fork(session: SessionInfo, title: string, upTo: string | null = null): Promise<ForkOutcome> {
    if (!session.projectKey) return { session: null, status: NOT_FOUND };
    const result = await this.#sessions.fork(session.sessionId, session.projectKey, upTo, title);
    const sessionId = result.data?.session_id;
    if (!result.ok || !sessionId) return { session: null, status: result.status };
    return {
      session: { ...session, sessionId, title, lastActive: Date.now() / MILLIS_PER_SECOND, activity: null, resident: false, kept: false, rewind: null },
      status: result.status,
    };
  }

  forkSource(): SessionInfo | null {
    const sessionId = this.sessionId;
    return sessionId ? (this.listed ?? sessionInfo({ sessionId, projectKey: this.#projectKey(), path: this.cwd })) : null;
  }

  #askedHere = false;

  #sentHere() {
    this.#askedHere = true;
    this.mods.asked();
  }

  #readAloud() {
    if (!this.#askedHere || !readsNow(settings.speechAutoRead)) return;
    const last = this.messages.filter((item) => item.role === "assistant" && !item.ephemeral).at(-1);
    if (last?.text.trim()) speech.speakMarkdown(speechKey(this.sessionId, last.id), last.text);
  }

  #announceAsk(id: number, title: string) {
    if (this.#askedHere && readsNow(settings.speechAutoRead)) speech.speakText(speechKey(this.sessionId, id), title);
  }

  restoreComposer(text: string) {
    this.attachments = [];
    this.elements = [];
    this.replyTo = null;
    this.pendingInput = this.#restored(text);
  }

  #restored(text: string): string {
    const { attachments, elements, draft } = userContent({ text, attachments: null, images: null }, this.environment);
    const [reply] = repliesIn(text);
    this.addSharedAttachments(attachments);
    for (const element of elements) this.addElement(element);
    if (reply) this.replyTo ??= { ...reply, excerpt: this.replyExcerpt(reply.id) };
    return promptLine(draft);
  }

  consumePendingInput(): string | null {
    const value = this.pendingInput;
    this.pendingInput = null;
    return value;
  }

  #projectPath(projectKey: string | null): string | null {
    return this.historyProjects.find((item) => item.projectKey === projectKey)?.path ?? null;
  }

  selectHistoryProject(projectKey: string | null) {
    this.chooseHistoryProject(projectKey);
    if (this.busy || (!projectKey && this.sessionId)) return;
    const path = projectKey ? this.#projectPath(projectKey) : this.defaultCwd;
    if (path === null || path === this.cwd) return;
    this.#moveTo(path);
    if (!this.sessionId && !this.busy) this.#pushGeneration({ cwd: path });
  }

  answerInteraction(requestId: string, optionId: string) {
    this.#socket.sendInteractionResponse(requestId, optionId, null);
    this.#updateInteraction(requestId, (data) => (data.resolved === null ? { ...data, resolved: optionId } : data));
  }

  #dropStaleOverrides(capabilities: Capabilities) {
    const media = this.media;
    if (media && !this.started && !capabilities.mediaModels[media.kind].some((item) => item.id === media.model)) this.setMedia(null);
    const staleModel = !!this.modelOverride && !capabilities.models.some((item) => item.id === this.modelOverride);
    const model = staleModel ? capabilities.defaults.model : this.modelOverride || capabilities.defaults.model;
    const stale = {
      account:
        !!this.accountOverride &&
        ![...capabilities.accounts, ...capabilities.signedOut].some((item) => item.id === this.accountOverride),
      model: staleModel,
      effort: !!this.effortOverride && !effortLevelsFor(capabilities, model).includes(this.effortOverride),
      permissionMode:
        !!this.permissionOverride &&
        !capabilities.permissionModes.some((item) => item.id === this.permissionOverride),
    };
    if (!Object.values(stale).some(Boolean)) return;
    if (stale.account) this.accountOverride = "";
    if (stale.model) this.modelOverride = "";
    if (stale.effort) this.effortOverride = "";
    if (stale.permissionMode) this.permissionOverride = "";
    this.onOverrides?.({
      ...(stale.account ? { account: "" } : {}),
      ...(stale.model ? { model: "" } : {}),
      ...(stale.effort ? { effort: "" } : {}),
      ...(stale.permissionMode ? { permissionMode: "" } : {}),
    });
  }

  setPermissionMode(mode: string) {
    this.onOverrides?.({ permissionMode: mode });
    this.permissionOverride = mode;
    if (this.connected) this.#socket.sendSetPermissionMode(mode);
    else this.#unsent.add("permissionMode");
  }

  closeResident() {
    if (this.connected && !this.inTerminal) this.#socket.sendCloseResident();
    else if (this.sessionId && this.agent) void createAgentsApi(() => this.environment).closeResident(this.agent, this.sessionId);
    else if (this.sessionId) void this.#sessions.closeResident(this.sessionId);
  }

  setShown(shown: boolean) {
    if (shown === this.#shown) return;
    this.#shown = shown;
    this.#socket.sendShown(shown);
  }

  setModel(model: string) {
    this.onOverrides?.({ model });
    this.modelOverride = model;
    this.#pushGeneration({ model: model || this.model });
  }

  setMedia(choice: MediaChoice | null) {
    this.#storeMedia(choice);
    this.#pushGeneration(choice ? { media: choice } : { media: null, model: this.effectiveModel });
    if (!this.takesAttachments) this.attachments = [];
  }

  #storeMedia(choice: MediaChoice | null) {
    this.onOverrides?.({ media: choice });
    this.media = choice;
  }

  async answerLoweredCompact(window: number | null) {
    this.compactNoticeAnswered = true;
    await this.#settings.update({ compactNoticeAnswered: true, ...(window !== null ? { autoCompactWindow: window } : {}) });
    if (window !== null) floatNotice.undoable(t("COMPACT_KEPT", formatTokens(window)), () => this.#settings.update({ autoCompactWindow: null }));
  }

  setEffort(effort: string) {
    this.onOverrides?.({ effort });
    this.effortOverride = effort;
    this.#pushGeneration({ effort: effort || this.effort });
  }

  setUltracode(on: boolean) {
    const next = on === this.ultracode ? null : on;
    this.onOverrides?.({ ultracode: next });
    this.ultracodeOverride = next;
    this.#pushGeneration({ ultracode: on });
  }

  #usesProvider(id: string) {
    return (this.capabilities?.accounts ?? []).some((item) => item.id === id && item.provider);
  }

  setAccount(account: string) {
    const previous = this.effectiveAccount;
    const next = account || this.account;
    this.#storeAccount(account);
    this.#pushGeneration({ account: next });
    this.switchingAccount = this.#usesProvider(previous) || this.#usesProvider(next);
    void this.refreshServerInfo();
  }

  #storeAccount(account: string) {
    this.onOverrides?.({ account });
    this.accountOverride = account;
  }

  #adoptAccount(account: string | null) {
    if (!this.agent && account && account !== this.effectiveAccount) this.#storeAccount(account);
  }

  adoptGeneration({ account, model, effort, ultracode, permissionMode, media }: Generation) {
    if (this.agent) return;
    if ((media || this.sessionId !== null) && !sameMedia(media, this.media) && !this.#unsent.has("media")) this.#storeMedia(media);
    const kept = (field: SyncedField, value: string | null, current: string): value is string =>
      !!value && value !== current && !this.#unsent.has(field);
    const adopted: Partial<ChatOverrides> = {};
    if (kept("account", account, this.effectiveAccount)) adopted.account = this.accountOverride = account;
    if (kept("model", model, this.effectiveModel)) adopted.model = this.modelOverride = model;
    if (kept("effort", effort, this.effectiveEffort)) adopted.effort = this.effortOverride = effort;
    if (ultracode !== null && ultracode !== this.effectiveUltracode && !this.#unsent.has("ultracode")) {
      adopted.ultracode = this.ultracodeOverride = ultracode;
    }
    if (kept("permissionMode", permissionMode, this.effectivePermissionMode)) {
      adopted.permissionMode = this.permissionOverride = permissionMode;
    }
    if (Object.keys(adopted).length) this.onOverrides?.(adopted);
    if (adopted.account) void this.refreshServerInfo();
  }

  #sendUnsent() {
    const fields = this.#unsent;
    if (!fields.size) return;
    this.#unsent = new Set();
    const patch = {
      ...(fields.has("model") ? { model: this.effectiveModel } : {}),
      ...(fields.has("effort") ? { effort: this.effectiveEffort } : {}),
      ...(fields.has("ultracode") ? { ultracode: this.effectiveUltracode } : {}),
      ...(fields.has("account") ? { account: this.effectiveAccount } : {}),
      ...(fields.has("media") ? { media: this.media } : {}),
    };
    if (Object.keys(patch).length) this.#socket.sendSetGeneration(patch);
    if (fields.has("permissionMode")) this.#socket.sendSetPermissionMode(this.permissionOverride);
  }

  setStreamTokens(value: string) {
    this.#storeStreaming(value === "" ? null : value === "on");
  }

  #storeStreaming(next: boolean | null) {
    this.onOverrides?.({ streaming: next });
    this.streamingOverride = next;
    this.#pushGeneration({ partial: next ?? this.streamTokens });
  }

  runCommand(command: CommandOption) {
    if (command.kind === "usage" || command.kind === "session_info" || command.kind === "reload") {
      this.#appendLocal(newMessage(this.#nextId++, "user", { text: `/${command.name}`, ephemeral: true }));
      if (command.kind === "usage") this.#socket.sendUsage();
      else if (command.kind === "session_info") this.#socket.sendSessionInfo();
      else this.#socket.sendReload(command.name);
      return;
    }
    if (command.kind === "client" && command.name === "clear") {
      this.clearConversation();
      return;
    }
    this.send(`/${command.name}`);
  }

  clearConversation() {
    if (this.streaming) return;
    const sessionId = this.sessionId;
    const project = this.projectKey;
    this.newSession();
    if (!sessionId || !project) return;
    void this.#sessions.remove(sessionId, project);
    this.list?.forgetSession(sessionId);
  }

  async autoRename(session: SessionInfo) {
    if (!session.projectKey) return;
    const title = await this.#sessions.autoRename(
      session.sessionId,
      session.projectKey,
      this.accountOverride || this.account,
    );
    if (title) this.#updateHistoryTitle(session.sessionId, title);
  }

  async rename(session: SessionInfo, title: string) {
    const clean = title.trim();
    if (!session.projectKey || !clean) return;
    if (await this.#sessions.rename(session.sessionId, session.projectKey, clean)) {
      this.#updateHistoryTitle(session.sessionId, clean);
    }
  }

  async setColor(session: SessionInfo, color: string | null) {
    if (!session.projectKey) return;
    if (!(await this.#sessions.setColor(session.sessionId, session.projectKey, color ?? ""))) return;
    const known = this.list?.sessions.find((item) => item.sessionId === session.sessionId);
    if (known) this.list?.upsertSession({ ...known, color });
    if (this.sessionId === session.sessionId) this.sessionColor = color;
  }

  readonly categories = $derived(this.list?.categories ?? []);
  readonly placement = $derived(this.list?.placement ?? {});

  readonly historyCategories = $derived.by(() => {
    const project = this.historyProject;
    if (!project) return this.categories;
    const used = new Set(this.historySessions.map((item) => this.placement[item.sessionId]?.categoryId));
    return this.categories.filter((item) => item.projectKey === project || (!item.projectKey && used.has(item.id)));
  });

  categoriesFor(projectKey: string | null): ChatCategory[] {
    return this.categories.filter((item) => !item.projectKey || item.projectKey === projectKey);
  }

  readonly scopedCategories = $derived(
    this.lockedProject ? this.categoriesFor(this.lockedProject) : this.categories,
  );

  async setChatOrder(order: string) {
    if (order === this.chatOrder) return;
    if (order === "manual") await this.#seedManualOrder();
    if (this.list) this.list.chatOrder = order;
    await this.#settings.update({ chatOrder: order });
  }

  async #seedManualOrder() {
    const ordered = [...this.historySessions].sort((a, b) => (b.lastActive ?? 0) - (a.lastActive ?? 0));
    const missing = ordered.filter((item) => !this.placement[item.sessionId]).map((item) => item.sessionId);
    if (missing.length) await this.#sessions.seedOrder(missing);
  }

  async setDefaultCategory(categoryId: string) {
    if (categoryId === this.defaultCategory) return;
    if (this.list) this.list.defaultCategory = categoryId;
    await this.#settings.update({ defaultCategory: categoryId });
  }

  async createCategory(name: string, color: string | null = null) {
    const clean = name.trim();
    if (!clean) return;
    const created = await this.#sessions.createCategory(clean, color, this.historyProject);
    if (created) this.list?.upsertCategory(created);
  }

  async createCategoryFor(name: string, projectKey: string | null): Promise<ChatCategory | null> {
    const clean = name.trim();
    if (!clean) return null;
    const created = await this.#sessions.createCategory(clean, null, projectKey);
    if (created) this.list?.upsertCategory(created);
    return created;
  }

  async createCategoryWith(name: string, sessionId: string) {
    const owner = this.list?.sessions.find((item) => item.sessionId === sessionId)?.projectKey ?? null;
    const created = await this.createCategoryFor(name, owner);
    if (created) await this.#sessions.placeSession(sessionId, created.id, 0);
  }

  async renameCategory(category: ChatCategory, name: string) {
    const clean = name.trim();
    if (!clean) return;
    const updated = await this.#sessions.updateCategory(category.id, { name: clean });
    if (updated) this.list?.upsertCategory(updated);
  }

  async setCategoryProject(category: ChatCategory, projectKey: string) {
    const updated = await this.#sessions.updateCategory(category.id, { project_key: projectKey });
    if (updated) this.list?.upsertCategory(updated);
  }

  async setCategoryColor(category: ChatCategory, color: string | null) {
    const updated = await this.#sessions.updateCategory(category.id, { color: color ?? "" });
    if (updated) this.list?.upsertCategory(updated);
  }

  isCategoryCollapsed(categoryId: string): boolean {
    return settings.collapsedCategories.includes(categoryId);
  }

  toggleCategory(category: ChatCategory) {
    const folded = settings.collapsedCategories;
    settings.collapsedCategories = folded.includes(category.id)
      ? folded.filter((id) => id !== category.id)
      : [...folded, category.id];
  }

  isCategoryHidden(categoryId: string): boolean {
    return settings.hiddenCategories.includes(categoryId);
  }

  toggleCategoryHidden(categoryId: string) {
    const hidden = settings.hiddenCategories;
    settings.hiddenCategories = hidden.includes(categoryId)
      ? hidden.filter((id) => id !== categoryId)
      : [...hidden, categoryId];
  }

  isProjectHidden(projectKey: string): boolean {
    return settings.hiddenProjects.includes(projectKey);
  }

  toggleProjectHidden(projectKey: string) {
    const hidden = settings.hiddenProjects;
    settings.hiddenProjects = hidden.includes(projectKey)
      ? hidden.filter((key) => key !== projectKey)
      : [...hidden, projectKey];
  }

  async moveCategoryBefore(categoryId: string, beforeId: string | null) {
    const from = this.categories.findIndex((item) => item.id === categoryId);
    const rest = this.categories.filter((item) => item.id !== categoryId);
    const before = beforeId === null ? -1 : rest.findIndex((item) => item.id === beforeId);
    const index = before < 0 ? rest.length : before;
    if (from < 0 || index === from) return;
    this.list?.moveCategory(categoryId, index);
    const updated = await this.#sessions.updateCategory(categoryId, { index });
    if (updated) this.list?.upsertCategory(updated);
  }

  async deleteCategory(category: ChatCategory) {
    if (await this.#sessions.deleteCategory(category.id)) this.list?.removeCategory(category.id);
  }

  async placeSession(sessionId: string, categoryId: string | null, index: number | null = null) {
    await this.#sessions.placeSession(sessionId, categoryId, index);
  }

  async trash() {
    const trash = await this.#sessions.trash();
    return { ...trash, items: trash.items.filter((item) => openableIn(this.environment, item.projectKey)) };
  }

  async openTrashed(sessionId: string, projectKey: string) {
    if (this.sessionId !== null || this.#trashed) this.newSession();
    const opening = { sessionId, projectKey };
    this.#openingTrashed = opening;
    const item = (await this.trash()).items.find((entry) => entry.sessionId === sessionId);
    if (this.#openingTrashed !== opening) return;
    if (item) await this.openViewOnly(item.projectKey ? item : { ...item, projectKey });
    else this.#openingTrashed = null;
  }

  async openViewOnly(item: TrashedSession) {
    this.newSession();
    this.viewOnly = item;
    this.transcriptLoading = true;
    const page = await this.#sessions.messages(
      item.sessionId,
      item.projectKey,
      HISTORY_PAGE,
      null,
      settings.visibility,
      true,
    );
    if (this.viewOnly !== item) return;
    this.messages = this.#rowsOf(page?.items ?? [], item.sessionId, item.projectKey);
    this.#setPaging(page && page.items.length ? page.startIndex : null, !page?.hasMore, page?.earlier ?? null, null);
    this.contextTokens = page?.contextTokens ?? null;
    this.promptCache = page?.cache ?? null;
    this.mediaBytes = page?.mediaBytes ?? null;
    this.transcriptLoading = false;
  }

  closeViewOnly() {
    if (!this.viewOnly) return;
    this.viewOnly = null;
    this.newSession();
  }

  async restoreViewOnly() {
    const item = this.viewOnly;
    if (!item) return;
    await this.restoreTrashed(item.sessionId);
    this.viewOnly = null;
    this.newSession();
    this.openSession(
      sessionInfo({ sessionId: item.sessionId, projectKey: item.projectKey, path: item.path, title: item.title }),
    );
  }

  async purgeViewOnly() {
    const item = this.viewOnly;
    if (!item) return;
    await this.purgeTrashed(item.sessionId);
    this.closeViewOnly();
  }

  async restoreTrashed(sessionId: string) {
    await this.#sessions.restoreTrashed(sessionId);
  }

  async purgeTrashed(sessionId: string) {
    await this.#sessions.purgeTrashed(sessionId);
  }

  async emptyTrash() {
    if (!this.lockedProject) {
      await this.#sessions.emptyTrash();
      return;
    }
    for (const item of (await this.trash()).items) await this.#sessions.purgeTrashed(item.sessionId);
  }

  async addProject(path: string, name: string | null = null) {
    const clean = path.trim();
    if (!clean) return null;
    return await this.#sessions.addProject(clean, name?.trim() || null);
  }

  async renameProject(project: ProjectInfo, name: string) {
    const clean = name.trim();
    if (clean === (project.name ?? "")) return;
    await this.#sessions.renameProject(project.projectKey, clean, project.path);
  }

  async deleteProject(project: ProjectInfo, withChats: boolean): Promise<string | null> {
    const { projectKey } = project;
    const path = project.path ?? "";
    if (this.agent && withChats) {
      const deleted = await createAgentsApi(() => this.environment).forgetFolder(this.agent, path);
      if (!deleted.ok) return deleted.failure ? agentFailureText(deleted.failure) : t("CONNECTION_ERROR");
    }
    const gone =
      this.agent || !withChats
        ? await this.#sessions.removeProject(projectKey, path)
        : await this.#sessions.deleteProject(projectKey);
    if (!gone) return t("ACTION_FAILED");
    this.list?.forgetProject(projectKey);
    if (this.agent) return null;
    if (this.historyProject === projectKey) this.selectHistoryProject(null);
    if (withChats && this.projectKey === projectKey) this.newSession();
    return null;
  }

  async move(session: SessionInfo, targetCwd: string): Promise<boolean> {
    const cwd = targetCwd.trim();
    if (!session.projectKey || !cwd) return false;
    const movedKey = await this.#sessions.move(session.sessionId, session.projectKey, cwd);
    if (!movedKey) return false;
    const known = this.list?.sessions.find((item) => item.sessionId === session.sessionId);
    if (known) this.list?.upsertSession({ ...known, projectKey: movedKey, path: cwd });
    if (this.sessionId === session.sessionId) {
      this.#moveTo(cwd);
      this.projectKey = movedKey;
    }
    return true;
  }

  async closeResidentOf(session: SessionInfo) {
    if (session.sessionId === this.sessionId) {
      this.closeResident();
      return;
    }
    await this.#sessions.closeResident(session.sessionId);
  }

  async remove(session: SessionInfo) {
    if (!session.projectKey) return;
    if (!(await this.#sessions.remove(session.sessionId, session.projectKey))) return;
    this.list?.forgetSession(session.sessionId);
  }

  #updateHistoryTitle(sessionId: string, title: string) {
    const known = this.list?.sessions.find((item) => item.sessionId === sessionId);
    if (known) this.list?.upsertSession({ ...known, title });
  }

  #pushGeneration(patch: Parameters<ChatSocket["sendSetGeneration"]>[0]) {
    if (this.connected) {
      this.#socket.sendSetGeneration(patch);
      return;
    }
    for (const field of ["media", "model", "effort", "ultracode", "account"] as const) if (field in patch) this.#unsent.add(field);
  }

  async refreshServerInfo(reuseKnown = false) {
    const request = ++this.#serverInfoRequest;
    const account = this.accountOverride || this.account;
    const known = reuseKnown ? serverSettings.knownFor(this.environment, account) : null;
    const snapshotRequest = known ? Promise.resolve(known.snapshot) : this.#settings.get();
    const capabilities = known ? known.capabilities : await this.#capabilities.capabilities(account);
    if (request !== this.#serverInfoRequest) return false;
    this.switchingAccount = false;
    if (capabilities) {
      this.capabilities = capabilities;
      backend.rememberScheme(this.environment, capabilities.sharedScheme);
      this.#dropStaleOverrides(capabilities);
      this.account = capabilities.defaults.account || this.account;
      this.permissionMode = capabilities.defaults.permissionMode || this.permissionMode;
      this.model = capabilities.defaults.model || this.model;
      this.effort = capabilities.defaults.effort || this.effort;
    } else if (!backend.schemeOf(this.environment)) {
      const version = await this.#capabilities.versionInfo();
      if (version) backend.rememberScheme(this.environment, version.sharedScheme);
    }
    const snapshot = await snapshotRequest;
    if (request !== this.#serverInfoRequest) return false;
    if (capabilities && snapshot && !known) serverSettings.remember(this.environment, account, capabilities, snapshot);
    if (snapshot) {
      this.model = servedModel(capabilities ?? this.capabilities, snapshot.model);
      this.effort = snapshot.effort;
      this.ultracode = snapshot.ultracode;
      this.permissionMode = snapshot.permissionMode;
      this.streamTokens = snapshot.streaming;
      this.autoCompact = snapshot.autoCompact;
      this.compactWindow = snapshot.autoCompactWindow;
      this.compactNoticeAnswered = snapshot.compactNoticeAnswered;
      this.modsState = snapshot.modSurfaces !== true ? "off" : snapshot.persistentSessions ? "ready" : "needs_persistent";
      if (snapshot.modSurfaces === false) this.mods.applyState(emptyModState());
      this.list?.applySettings(snapshot);
      this.serverVisibility = {
        simple: snapshot.simpleMode,
        steps: snapshot.groupSteps,
        tokens: snapshot.showTokens,
        timings: snapshot.showTimings,
        thinking: snapshot.showThinking,
        tool_use: snapshot.showToolUse,
        file_change: snapshot.showFileChange,
        hooks: snapshot.showHooks,
        notices: snapshot.showNotices,
        compact: snapshot.showCompact,
      };
    }
    this.capabilitiesReady = true;
    return !known && !!capabilities && !!snapshot;
  }

  #beginSwitch() {
    this.switching = true;
    this.#switchStarted = false;
  }

  #endSwitch() {
    this.switching = false;
    this.#switchStarted = false;
  }

  #startSession(resume: string | null) {
    if (this.switching) this.#switchStarted = true;
    this.#freeze();
    if (this.#frozen === null && resume) this.transcriptLoading = true;
    this.#startedCwd = this.cwd;
    this.#socket.sendStart({
      cwd: this.cwd,
      permissionMode: this.permissionOverride || null,
      resume,
      model: this.modelOverride || null,
      effort: this.effortOverride || null,
      ultracode: this.ultracodeOverride,
      partial: this.effectiveStreamTokens,
      account: this.accountOverride || null,
      visibility: settings.visibility,
      agent: this.agent,
      locale: i18n.resolved,
      terminal: settings.chatOpenMode === "terminal",
      shown: this.#shown,
      media: resume ? null : this.media,
    });
  }

  syncVisibility() {
    this.#socket.sendVisibility(settings.visibility);
    this.#reloadOnDone = this.streaming;
    if (this.agent && this.streaming) return;
    void this.#reloadConversation({ keepLive: this.streaming });
  }

  #fromEvent(role: Role, patch: Partial<ChatMessage> = {}): ChatMessage {
    return newMessage(this.#nextId++, role, { timestamp: this.#eventAt, ...patch });
  }

  #append(item: ChatMessage) {
    const above =
      this.#optimisticChipId !== null && (this.#resting || this.#eventBefore === this.#optimisticChipId)
        ? this.messages.findIndex((row) => row.id === this.#optimisticMessageId)
        : -1;
    this.messages =
      above < 0
        ? [...this.messages, ...this.#takeHeld(), item]
        : [...this.messages.slice(0, above), item, ...this.messages.slice(above)];
    this.#capFromTail(MESSAGE_TAIL_CAP);
  }

  #appendLocal(item: ChatMessage) {
    if (this.streaming && this.#assistantId !== null) this.#held = [...this.#held, item];
    else this.#append(item);
  }

  #breakStream() {
    this.#assistantId = null;
    this.#thinkingId = null;
  }

  #labeled(session: CurrentSession): CurrentSession {
    const capabilities = this.capabilities;
    return {
      ...session,
      model: session.model && modelLabel(capabilities?.models, session.model),
      account: session.account && accountLabel(capabilities, session.account),
      permissionMode: session.permissionMode && optionLabel(capabilities?.permissionModes, session.permissionMode),
    };
  }

  #appendShown(item: ChatMessage, local: boolean | undefined) {
    if (local) {
      this.#appendLocal(item);
      return;
    }
    this.#breakStream();
    this.#append(item);
  }

  #takeHeld(): ChatMessage[] {
    const held = this.#held;
    this.#held = [];
    return held;
  }

  #flushHeld() {
    if (this.#held.length) this.messages = [...this.messages, ...this.#takeHeld()];
  }

  #capFromTail(cap: number) {
    if (!this.followBottom || this.messages.length <= cap) return;
    const last = this.messages.length - cap;
    const cut = this.messages.findLastIndex((item, index) => index <= last && item.sourceIndex >= 0);
    if (cut <= 0) return;
    this.messages = this.messages.slice(cut);
    this.#setPaging(this.messages[0].sourceIndex, false, null, this.messages[0].beforeCompaction);
  }

  async #indexLive() {
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    const held = this.messages;
    const live = held.filter((item) => item.sourceIndex < 0 && !item.ephemeral).length;
    if (!sessionId || !project || !live || this.agent) return;
    const page = await this.#sessions.messages(sessionId, project, Math.min(live, MESSAGE_TAIL_CAP), null, settings.visibility);
    if (!page || sessionId !== this.sessionId) return;
    const stored = this.#rowsOf(page.items, sessionId, project);
    const positions = new Map<string, number>();
    const repeated = new Set<string>();
    const indexed = new Map(stored.map((item, at) => [item.sourceIndex, at]));
    stored.forEach((item, at) => {
      const key = matchKey(item);
      if (key === null) return;
      if (positions.has(key)) repeated.add(key);
      positions.set(key, at);
    });
    const found = new Map<number, number>();
    let bound = stored.length;
    for (let i = held.length - 1; i >= 0; i--) {
      const item = held[i];
      if (item.sourceIndex >= 0) {
        const at = item.beforeCompaction === null ? indexed.get(item.sourceIndex) : undefined;
        if (at === undefined) break;
        bound = Math.min(bound, at);
        continue;
      }
      const key = item.ephemeral ? null : matchKey(item);
      const at = key === null || repeated.has(key) ? undefined : positions.get(key);
      if (at === undefined || at >= bound) continue;
      found.set(item.id, stored[at].sourceIndex);
      bound = at;
    }
    if (!found.size) return;
    this.messages = this.messages.map((item) => {
      const index = found.get(item.id);
      return index === undefined ? item : { ...item, sourceIndex: index };
    });
  }

  #projectKey(): string | null {
    if (this.projectKey) return this.projectKey;
    return this.cwd ? this.cwd.replace(/[^A-Za-z0-9]/g, "-") : null;
  }

  #resetTranscript() {
    this.mods.showTranscript(null);
    this.messages = [];
    this.#held = [];
    this.#transcriptOwner = null;
    this.#earlierPrompts = [];
    this.expansion.clear();
    this.todos = [];
    this.queue = [];
    this.contextTokens = null;
    this.contextWindow = null;
    this.promptCache = null;
    this.mediaBytes = null;
    this.calls = NO_CALLS;
    this.scheduled = [];
    this.backgroundTasks = [];
    this.#setPaging(null, false, null, null);
    this.transcriptLoading = false;
    this.transcriptPaging = false;
    this.#breakStream();
    this.#sent.clear();
    this.#unacked.clear();
    this.#silent.clear();
    this.#optimisticChipId = null;
    this.#optimisticMessageId = null;
    this.#shownChips.clear();
    this.#flows.clear();
    this.#interrupting = false;
    this.#pendingTrim = null;
    this.#frozen = null;
  }

  async #loadSessionInto(session: SessionInfo, again = false): Promise<boolean | null> {
    const project = session.projectKey;
    if (!project) return false;
    const ticket = ++this.#loads;
    const page = await this.#sessions.messages(session.sessionId, project, HISTORY_PAGE, null, settings.visibility);
    if (ticket !== this.#loads) return null;
    if (!page) return false;
    if (!again) {
      this.#nextId = Math.max(0, ...this.#lost.map(({ notice }) => notice.id + 1));
      this.expansion.clear();
    }
    const rows = this.#rowsOf(page.items, session.sessionId, project);
    const loaded = again ? inPlaceOf(this.messages, rows) : rows;
    this.#dropArrived(loaded);
    this.#breakStream();
    this.#optimisticChipId = null;
    this.#optimisticMessageId = null;
    this.#shownChips.clear();
    this.#sent.clear();
    this.#unacked.clear();
    this.#silent.clear();
    this.#interrupting = false;
    this.#pendingTrim = null;
    if (session.path && session.path !== this.cwd) this.#moveTo(session.path);
    if (this.#frozen === null) this.mods.showTranscript(session.sessionId);
    this.messages = loaded;
    this.#transcriptOwner = session.sessionId;
    this.sessionId = session.sessionId;
    this.projectKey = page.project ?? project;
    this.sessionColor = session.color;
    this.todos = [];
    this.queue = [];
    this.#setPaging(page.items.length ? page.startIndex : null, !page.hasMore, page.earlier, null);
    this.transcriptPaging = false;
    this.backgroundTasks = [];
    this.contextTokens = page.contextTokens;
    this.promptCache = page.cache;
    this.mediaBytes = page.mediaBytes;
    this.#earlierPrompts = page.earlierPrompts;
    return true;
  }

  #reloadOnDone = false;
  #cutChannel: string | null = null;
  #rewindSeen: { sessionId: string | null; anchor: string | null } | null = null;

  followRewind(sessionId: string | null, anchor: string | null | undefined) {
    if (anchor === undefined) return;
    const seen = this.#rewindSeen;
    this.#rewindSeen = { sessionId, anchor };
    if (!anchor || seen?.sessionId !== sessionId || seen.anchor === anchor) return;
    void this.#reloadConversation({ keepLive: this.streaming });
  }

  reloadTranscript() {
    if (this.agent) this.#startSession(this.sessionId);
    else if (this.sessionId) this.#recoverTranscript();
  }

  #recoverTranscript() {
    this.transcriptLoading = this.messages.length === 0;
    void this.#reloadConversation({ keepLive: this.streaming }).then(() => {
      this.transcriptLoading = false;
    });
  }

  #liveRows(rows: ChatMessage[], keepLive: boolean): ChatMessage[] {
    if (!keepLive && !this.streaming) return [];
    const live = this.messages.slice(this.messages.findLastIndex((item) => item.sourceIndex >= 0) + 1);
    const written = new Set(rows.flatMap((item) => (item.role === "user" && item.uuid ? [item.uuid] : [])));
    const from = live.findLastIndex((item) => item.role === "user" && (!keepLive || (item.uuid !== null && written.has(item.uuid))));
    return from < 0 ? (keepLive ? live : []) : live.slice(from);
  }

  async #reloadConversation({ keepLive = false } = {}) {
    if (this.agent) {
      this.#socket.sendHistory();
      return;
    }
    const sessionId = this.sessionId;
    const project = this.#projectKey();
    if (!sessionId || !project) return;
    const ticket = ++this.#reloads;
    const page = await this.#sessions.messages(sessionId, project, HISTORY_PAGE, null, settings.visibility);
    if (!page || ticket !== this.#reloads || sessionId !== this.sessionId) return;
    const rows = this.#rowsOf(page.items, sessionId, project);
    const carried = this.#liveRows(rows, keepLive);
    const replaced = this.messages.filter((item) => !carried.includes(item));
    const loaded = inPlaceOf(replaced, rows);
    this.#dropArrived(loaded);
    if (!keepLive && !carried.length) this.#breakStream();
    const live = loaded.some((item) => item.role === "compact") ? withoutLiveCompact(carried) : carried;
    this.messages = live.length ? [...loaded.slice(0, promptAt(loaded, live, replaced)), ...live] : loaded;
    const shown = new Set(this.messages.map((item) => item.id));
    if (this.#optimisticMessageId !== null && !shown.has(this.#optimisticMessageId)) {
      this.#optimisticChipId = null;
      this.#optimisticMessageId = null;
    }
    for (const [id, row] of [...this.#shownChips]) if (!shown.has(row)) this.#shownChips.delete(id);
    const pending = new Set(this.queue.map((item) => item.id));
    for (const id of [...this.#sent]) if (!pending.has(id)) this.#sent.delete(id);
    for (const id of [...this.#unacked]) if (!pending.has(id)) this.#unacked.delete(id);
    for (const id of [...this.#silent]) if (id !== this.#optimisticChipId) this.#silent.delete(id);
    this.#interrupting = false;
    this.#pendingTrim = null;
    this.#transcriptOwner = sessionId;
    this.#setPaging(page.items.length ? page.startIndex : null, !page.hasMore, page.earlier, null);
    this.transcriptLoading = false;
    this.transcriptPaging = false;
    this.#earlierPrompts = page.earlierPrompts;
  }

  #sessionUrl(sessionId: string, projectKey: string | null, path: string): string {
    const trashed = this.viewOnly?.sessionId === sessionId ? "&trashed=true" : "";
    return `${baseUrlOf(this.environment)}/sessions/${sessionId}/${path}?project=${encodeURIComponent(projectKey ?? "")}${trashed}`;
  }

  generatedWith(path: string): Generated | null {
    return this.messages.find((item) => item.generated?.files.includes(path))?.generated ?? null;
  }

  #dropFrames() {
    if (this.messages.some((item) => item.generated?.pending)) this.messages = this.messages.filter((item) => !item.generated?.pending);
  }

  redraw() {
    const last = this.messages.findLast((item) => item.role === "user");
    if (!last) return;
    const { draft, paths } = userParts(last);
    this.send(draft, paths);
  }

  #imageUrls(refs: string[] | null, sessionId: string, projectKey: string | null): string[] | null {
    return refs?.length ? refs.map((ref) => this.#sessionUrl(sessionId, projectKey, `images/${ref}`)) : null;
  }

  #mediaUrls(media: MediaRef[] | null, sessionId: string, projectKey: string | null): ResultMedia[] | null {
    return media?.length
      ? media.map(({ ref, kind }) => ({ kind, url: this.#sessionUrl(sessionId, projectKey, `media/${ref}`) }))
      : null;
  }

  #rowsOf(items: SessionMessage[], sessionId: string, projectKey: string | null, beforeCompaction: string | null = null): ChatMessage[] {
    return this.#nest(
      items.filter(isVisible).map((item) => this.#fromSession(item, this.#nextId++, sessionId, projectKey, beforeCompaction)),
    );
  }

  #fromSession(
    item: SessionMessage,
    id: number,
    sessionId: string,
    projectKey: string | null,
    beforeCompaction: string | null = null,
  ): { message: ChatMessage; parent: string | null } {
    return {
      message: newMessage(id, item.role, {
        beforeCompaction,
        text: item.text,
        toolName: item.name,
        toolMcp: item.mcp,
        toolStandalone: item.standalone,
        toolChat: item.toolChat,
        toolUseId: item.toolUseId,
        path: item.path,
        interaction: item.interaction,
        diffLines: item.diffLines,
        notebookCell: item.notebookCell,
        files: item.files,
        generated: item.generated,
        query: item.query,
        statements: item.statements,
        findings: item.findings,
        sent: item.sent,
        workflow: item.workflow,
        compact: item.compact,
        agentRun: item.agentRun,
        agentResult: item.agentResult,
        thinkingTokens: item.thinkingTokens,
        durationMs: item.durationMs,
        toolFailed: item.toolFailed,
        toolBlockedBy: item.toolBlockedBy,
        toolStopped: item.toolStopped,
        sourceIndex: item.index,
        labelOnly: item.labelOnly,
        rawOutput: item.rawOutput,
        result: item.result,
        resultMedia: this.#mediaUrls(item.resultMedia, sessionId, projectKey),
        resume: item.resume,
        images: this.#imageUrls(item.images, sessionId, projectKey),
        timestamp: item.timestamp,
        uuid: item.uuid,
        replies: item.replies,
        quickReply: item.quickReply,
      }),
      parent: item.parent,
    };
  }

  #nest(flat: { message: ChatMessage; parent: string | null }[]): ChatMessage[] {
    const result: ChatMessage[] = [];
    const agentAt = new Map<string, number>();
    for (const { message: item, parent } of flat) {
      if (parent !== null) {
        const index = agentAt.get(parent);
        if (index !== undefined && AGENT_CHILD_ROLES.includes(item.role)) {
          result[index] = { ...result[index], children: [...result[index].children, item] };
        }
        continue;
      }
      if (PARENT_ROLES.includes(item.role) && item.toolUseId) agentAt.set(item.toolUseId, result.length);
      result.push(item);
    }
    return result;
  }

  #pumpQueue() {
    if (this.connection !== "connected" || this.switching) return;
    for (const item of this.queue) {
      if (this.#sent.has(item.id)) continue;
      if (this.#socket.sendPrompt(item.text, item.attachments, item.id)) {
        this.#sent.add(item.id);
        this.#unacked.add(item.id);
        this.#sentHere();
      }
    }
  }

  #applyQueueSnapshot(items: QueuedMessage[]) {
    for (const item of items) this.#unacked.delete(item.id);
    this.#takeLost(items.map((item) => item.id));
    const held = new Set(items.map((item) => item.id));
    const local = this.queue.filter(
      (item) => !held.has(item.id) && (this.#unacked.has(item.id) || !this.#sent.has(item.id)),
    );
    this.queue = [...items, ...local];
    this.#sent.clear();
    for (const item of items) this.#sent.add(item.id);
    for (const id of this.#unacked) this.#sent.add(id);
  }

  #findInteraction(requestId: string): InteractionData | null {
    return (
      [...this.messages, ...this.sideMessages].find((item) => item.interaction?.requestId === requestId)
        ?.interaction ?? null
    );
  }

  #childrenAfter(children: ChatMessage[], event: ServerEvent): ChatMessage[] {
    const last = children.at(-1);
    switch (event.type) {
      case "assistant_text":
        if (!event.text) return children;
        return last?.role === "assistant"
          ? [...children.slice(0, -1), { ...last, text: last.text + event.text, timestamp: this.#eventAt }]
          : [...children, this.#fromEvent("assistant", { text: event.text })];
      case "thinking": {
        const grown = last?.role === "thinking" && !last.labelOnly ? grownThought(last, event) : null;
        return last && grown
          ? [...children.slice(0, -1), { ...last, ...grown, timestamp: this.#eventAt }]
          : [...children, this.#fromEvent("thinking", thoughtFields(event))];
      }
      case "thinking_time":
        return last?.role === "thinking"
          ? [...children.slice(0, -1), { ...last, durationMs: (last.durationMs ?? 0) + event.ms }]
          : children;
      case "tool_use":
        return [...children, this.#toolRow(event)];
      case "file_change":
        return [...children, this.#fromEvent("file_change", fileChangeFields(event))];
      case "hook":
        return [...children, this.#fromEvent("hook", hookFields(event))];
      case "tool_result":
        return this.#answered(children, event);
      default:
        return children;
    }
  }

  /** The rows with what a result brought to its call, the same ones when it brought nothing. */
  #answered(rows: ChatMessage[], event: EventOf<"tool_result">): ChatMessage[] {
    const { toolUseId, content, media, ms, failed, chat } = event;
    if (!toolUseId || (!failed && [content, media, ms, chat].every((value) => value === null))) return rows;
    return rows.map((row) =>
      row.toolUseId === toolUseId
        ? {
            ...row,
            result: content ?? row.result,
            resultMedia: this.#mediaUrls(media, this.sessionId ?? "", this.projectKey) ?? row.resultMedia,
            durationMs: ms ?? row.durationMs,
            statements: event.statements ?? row.statements,
            toolFailed: failed || row.toolFailed,
            toolBlockedBy: event.blockedBy ?? row.toolBlockedBy,
            toolStopped: event.stopped ?? row.toolStopped,
            toolChat: chat ?? row.toolChat,
            sent: row.sent && { ...row.sent, to: event.to ?? row.sent.to },
          }
        : row,
    );
  }

  #toolRow(event: EventOf<"tool_use">): ChatMessage {
    const workflow = event.id ? (this.#flows.get(event.id) ?? null) : null;
    return this.#fromEvent("tool", { ...toolFields(event), workflow, durationMs: event.ms });
  }

  #onWorkflow(id: string, run: WorkflowRun) {
    this.#flows.set(id, grownRun(this.#flows.get(id) ?? null, run));
    const grown = (row: ChatMessage) => (row.toolUseId === id ? { ...row, workflow: grownRun(row.workflow, run) } : row);
    this.messages = this.messages.map((item) =>
      item.children.some((child) => child.toolUseId === id) ? { ...item, children: item.children.map(grown) } : grown(item),
    );
  }

  #onAgentChild(parent: string, event: ServerEvent) {
    for (const item of this.messages) {
      if (PARENT_ROLES.includes(item.role) && item.toolUseId === parent) {
        item.children = this.#childrenAfter(item.children, event);
      }
    }
  }

  #alreadyShown(body: string, attachments: string[], uuid: string | null): ChatMessage | null {
    const last = this.messages.findLast((item) => item.role === "user");
    if (!last || last.sourceIndex >= 0 || last.text !== body) return null;
    if (last.uuid !== null && last.uuid !== uuid) return null;
    if (last.id === this.#optimisticMessageId || [...this.#shownChips.values()].includes(last.id)) return null;
    const prefix = `${this.uploadDir}/`;
    const names = (list: string[]) =>
      list.map((item) => (item.startsWith(prefix) ? item.slice(prefix.length) : item)).join("\n");
    return names(last.attachments ?? []) === names(attachments) ? last : null;
  }

  #excerptsIn(text: string): ReplyExcerpts {
    return Object.fromEntries(
      repliesIn(text).flatMap(({ id }) => {
        const excerpt = this.replyExcerpt(id);
        return excerpt ? [[id, excerpt]] : [];
      }),
    );
  }

  #onQuickReply(ids: string[], uuid: string | null, text: string) {
    const row = this.#shownRow(ids) ?? (uuid === null ? undefined : this.messages.find((item) => item.uuid === uuid)?.id);
    if (row !== undefined) this.messages = this.messages.map((item) => (item.id === row ? { ...item, quickReply: text } : item));
  }

  #onRequeued(ids: string[]) {
    const shown = this.#shownRow(ids);
    ids.forEach((id) => this.#shownChips.delete(id));
    if (shown !== undefined) this.messages = this.messages.filter((item) => item.id !== shown);
  }

  #dropReplaced(uuids: string[]) {
    if (uuids.length) this.messages = this.messages.filter((item) => !item.uuid || !uuids.includes(item.uuid));
  }

  #shownRow(ids: string[]): number | undefined {
    const shown = ids.map((id) => this.#shownChips.get(id)).find((id) => id !== undefined);
    return this.messages.some((item) => item.id === shown) ? shown : undefined;
  }

  #joinShown(ids: string[], kept: number | undefined) {
    const joined = new Set(ids.map((id) => this.#shownChips.get(id)).filter((id) => id !== kept));
    if (joined.size) this.messages = this.messages.filter((item) => !joined.has(item.id));
  }

  #tagShown(
    ids: string[],
    uuid: string | null,
    replies: ReplyExcerpts,
    ts: number | null,
    text = "",
    quickReply: string | null = null,
  ) {
    const shown = this.#shownRow(ids);
    if (uuid !== null) ids.forEach((id) => this.#shownChips.delete(id));
    if (shown === undefined) return;
    this.messages = this.messages.map((item) =>
      item.id === shown
        ? {
            ...item,
            text: text || item.text,
            uuid: uuid ?? item.uuid,
            replies: { ...item.replies, ...replies },
            quickReply: quickReply ?? item.quickReply,
            timestamp: ts ?? item.timestamp,
          }
        : item,
    );
  }

  #onDequeued(
    ids: string[],
    text: string | null,
    ts: number | null,
    uuid: string | null,
    replies: ReplyExcerpts,
    quickReply: string | null,
  ) {
    const body = text ?? "";
    const reconcile = this.#optimisticChipId !== null && ids.includes(this.#optimisticChipId);
    const attachments = [
      ...new Set(
        this.queue
          .filter((item) => ids.includes(item.id))
          .flatMap((item) => item.attachments)
          .map(sharedPath),
      ),
    ];
    if (uuid !== null) this.#joinShown(ids, (reconcile ? this.#optimisticMessageId : null) ?? this.#shownRow(ids));

    if (body || attachments.length) {
      if (this.#shownRow(ids) === undefined) this.#answering = true;
      const compacting = compacts(body);
      const excerpts = { ...this.#excerptsIn(body), ...replies };
      if (reconcile && this.#optimisticMessageId !== null) {
        const messageId = this.#optimisticMessageId;
        this.#openTurn(compacting);
        if (!compacting) {
          this.messages = this.messages.map((item) =>
            item.id === messageId
              ? {
                  ...item,
                  text: body,
                  uuid: uuid ?? item.uuid,
                  replies: { ...item.replies, ...excerpts },
                  quickReply: quickReply ?? item.quickReply,
                  timestamp: ts ?? item.timestamp,
                }
              : item,
          );
          if (uuid === null) ids.forEach((id) => this.#shownChips.set(id, messageId));
        }
      } else if (this.#shownRow(ids) !== undefined) {
        this.#tagShown(ids, uuid, excerpts, ts, compacting ? "" : body, quickReply);
      } else {
        this.#breakStream();
        this.#openTurn(compacting);
        const shown = compacting ? null : this.#alreadyShown(body, attachments, uuid);
        if (shown) {
          shown.uuid = uuid ?? shown.uuid;
          shown.timestamp = ts ?? shown.timestamp;
          shown.quickReply = quickReply ?? shown.quickReply;
        } else if (!compacting) {
          const messageId = this.#nextId++;
          this.#append(
            newMessage(messageId, "user", {
              text: body,
              attachments: attachments.length ? attachments : null,
              timestamp: ts ?? Date.now(),
              uuid,
              replies: excerpts,
              quickReply,
            }),
          );
          if (uuid === null) ids.forEach((id) => this.#shownChips.set(id, messageId));
        }
      }
    } else if (uuid !== null) {
      this.#tagShown(ids, uuid, replies, ts);
    }

    this.#forgetQueued(...ids);
  }

  #onHistoryChunk(
    sessionId: string,
    page: Pick<MessagesPage, "items" | "startIndex" | "hasMore" | "earlier" | "earlierPrompts">,
  ) {
    if (!this.transcriptPaging) return;
    this.transcriptLoading = false;
    this.transcriptPaging = false;
    if (sessionId === this.sessionId) this.#prependPage(page, this.#pagingUntil, sessionId, this.projectKey);
  }

  #onTail(items: SessionMessage[]) {
    const sessionId = this.sessionId;
    const appended = sessionId ? this.#rowsOf(items, sessionId, this.projectKey) : [];
    if (appended.length) this.messages = [...this.messages, ...appended];
  }

  #upsertTodo(id: string, content: string | null, status: string | null) {
    if (!id) return;
    if (status === "deleted") {
      this.todos = this.todos.filter((todo) => todo.id !== id);
      return;
    }
    const existing = this.todos.find((todo) => todo.id === id);
    const merged: TodoItem = {
      id,
      content: content ?? existing?.content ?? "",
      status: status ?? existing?.status ?? "pending",
      activeForm: "",
    };
    this.todos = existing ? this.todos.map((todo) => (todo.id === id ? merged : todo)) : [...this.todos, merged];
  }

  #stream(currentId: number | null, role: Role, text: string): number {
    if (currentId !== null) {
      const current = this.messages.findLast((item) => item.id === currentId);
      if (current) {
        current.text += text;
        current.timestamp = this.#eventAt;
      }
      return currentId;
    }
    const message = this.#fromEvent(role, { text });
    this.#append(message);
    return message.id;
  }

  #lastThought(): ChatMessage | undefined {
    const last = this.messages.findLast((item) => item.role === "thinking" || item.role === "user");
    return last?.role === "thinking" ? last : undefined;
  }

  #openThought(): ChatMessage | undefined {
    const last = this.#lastThought();
    return last?.durationMs === null ? last : undefined;
  }

  #growingThought(): ChatMessage | undefined {
    const row = this.messages.findLast((item) => item.id === this.#thinkingId) ?? this.#openThought();
    return row && (row.id === this.#thinkingId || (!row.text && !row.labelOnly)) ? row : undefined;
  }

  #updateInteraction(requestId: string, transform: (data: InteractionData) => InteractionData) {
    for (const items of [this.messages, ...Object.values(this.#sides).map((side) => side.messages)]) {
      for (const item of items) {
        if (item.interaction?.requestId === requestId) item.interaction = transform(item.interaction);
      }
    }
  }

  #componentHeadline(blocks: ComponentElement[]): string | null {
    for (const element of blocks) {
      if (element.type === "page") {
        const nested = this.#componentHeadline(element.blocks);
        if (nested) return nested;
      }
      if (element.type === "text" && element.text) return element.text;
    }
    return null;
  }

  #notificationBody(
    kind: string,
    blocks: ComponentElement[],
    toolName: string | null,
    input: string | null,
    title: string | null,
    summary: string | null,
  ): string | null {
    if (summary) return summary;
    if (kind === "component") {
      return (title ?? this.#componentHeadline(blocks))?.slice(0, NOTIFICATION_BODY_LENGTH) ?? null;
    }
    if (kind === "mods") return t("MOD_HOT_RELOAD_QUESTION");
    if (kind === "peer") return input?.slice(0, NOTIFICATION_BODY_LENGTH) || null;
    if (toolName !== "ExitPlanMode") return toolName?.slice(0, NOTIFICATION_BODY_LENGTH) ?? null;
    const heading = (input ?? "")
      .split("\n")
      .find((line) => line.trim())
      ?.replace(/^[#\s]+/, "")
      .trim()
      .slice(0, NOTIFICATION_BODY_LENGTH);
    return heading || t("PLAN");
  }

  #awaitingHistory(): boolean {
    return (
      this.agent !== null &&
      this.sessionId !== null &&
      (this.agentState?.status === "connecting" || this.agentState?.status === "loading") &&
      this.messages.length === 0
    );
  }

  #resetStreaming() {
    this.streaming = false;
    this.compacting = false;
    this.streamStatus = null;
    this.#breakStream();
  }

  #onEvent(side: boolean, parent: string | null, event: ServerEvent, at = Date.now(), before: string | null = null) {
    this.#eventBefore = before;
    try {
      this.#handleEvent(side, parent, event, at);
    } finally {
      this.#eventBefore = null;
    }
  }

  #handleEvent(side: boolean, parent: string | null, event: ServerEvent, at: number) {
    this.#eventAt = at;
    if (side) {
      this.#onSideEvent(event);
      return;
    }
    if (parent !== null) {
      this.#onAgentChild(parent, event);
      return;
    }
    if (this.#pendingTrim !== null && event.type !== "ready") {
      const trim = this.#pendingTrim;
      this.#pendingTrim = null;
      this.messages = trim(this.messages);
    }
    switch (event.type) {
      case "connecting":
        this.#abandonPage();
        if (event.resumed || (this.connection !== "connected" && this.connection !== "disconnected")) {
          this.connection = "connecting";
        }
        break;
      case "open":
        this.#setLostAside();
        if (this.#openLoad !== this.#loads) this.#startSession(this.sessionId);
        break;
      case "ready": {
        if (this.#frozen === null) this.#settling = this.#heldView();
        if (!this.#initialConsumed) {
          this.#initialConsumed = true;
          this.sessionColor = this.#initial?.color ?? this.sessionColor;
        }
        if (this.#switchStarted) this.#endSwitch();
        this.connection = "connected";
        this.#everConnected = true;
        this.mods.rebind();
        this.#attaching = true;
        this.#arrival += 1;
        this.arriving = true;
        this.#arrivingMods = null;
        this.sessionId = event.sessionId ?? this.sessionId;
        this.projectKey = event.project ?? this.projectKey;
        if (event.cwd && event.cwd !== this.cwd) {
          if (!this.sessionId && !this.agent && this.cwd !== this.#startedCwd) this.#pushGeneration({ cwd: this.cwd });
          else this.#moveTo(event.cwd);
        }
        this.streaming =
          (event.running && event.activity !== BACKGROUND_ACTIVITY) ||
          (this.#optimisticChipId !== null && !this.#sent.has(this.#optimisticChipId));
        this.activity = event.activity;
        this.resident = event.resident;
        this.backgroundTasks = [];
        if (event.resumed || event.stale || (this.#cutChannel !== null && event.channel !== this.#cutChannel)) this.#breakStream();
        const committed = event.committedCount;
        if (!event.resumed || !event.running) {
          this.messages = this.messages.filter((item) => !item.ephemeral);
          this.#pendingTrim = null;
        } else {
          this.#pendingTrim = (list) => {
            const kept = list.filter((item) => !item.ephemeral);
            const awaiting = (item: ChatMessage) => !!item.interaction && isPending(item.interaction);
            if (committed !== null) {
              return kept.filter(
                (item) => awaiting(item) || item.beforeCompaction !== null || (item.sourceIndex >= 0 && item.sourceIndex < committed),
              );
            }
            const lastUser = kept.findLastIndex((item) => item.role === "user");
            if (lastUser < 0) return kept;
            return [...kept.slice(0, lastUser + 1), ...kept.slice(lastUser + 1).filter(awaiting)];
          };
        }
        this.quickReply = event.quickReply;
        this.#applyQueueSnapshot(event.queued);
        this.adoptGeneration(event);
        this.#sendUnsent();
        if (!this.#serverInfoFresh) void this.refreshServerInfo();
        this.#serverInfoFresh = false;
        this.#pumpQueue();
        this.#flushOutbox();
        if (event.stale && this.sessionId) {
          this.#cutChannel = null;
          this.openSession(this.#knownSession(this.sessionId, this.#projectKey() ?? ""));
          break;
        }
        if (this.#cutChannel !== null && event.channel !== this.#cutChannel && !event.resumed && !event.running) {
          this.#resetStreaming();
          void this.#reloadConversation();
        }
        this.#cutChannel = null;
        break;
      }
      case "rejected":
        if (event.request === "load_history") this.#abandonPage();
        else if (event.request === "prompt" && event.id) {
          if (this.#sentAway.has(event.id)) this.#refuseAway(event.id);
          else this.#refuseShell(event.id);
        }
        break;
      case "assistant_text":
        this.#thinkingId = null;
        this.#assistantId = this.#stream(this.#assistantId, "assistant", event.text);
        break;
      case "thinking": {
        this.#assistantId = null;
        const row = event.labelOnly ? undefined : this.#growingThought();
        const grown = row && grownThought(row, event);
        if (row && grown) {
          Object.assign(row, grown, { timestamp: this.#eventAt });
          this.#thinkingId = row.id;
        } else {
          const thought = this.#fromEvent("thinking", thoughtFields(event));
          this.#append(thought);
          this.#thinkingId = event.labelOnly ? null : thought.id;
        }
        break;
      }
      case "working": {
        this.#breakStream();
        const last = this.messages.at(-1);
        const workingStep = { tool: event.tool, input: event.input, thinking: event.thinking };
        if (last?.role !== "working" || (event.id !== null && last.toolUseId !== event.id)) {
          this.#append(this.#fromEvent("working", { toolUseId: event.id, workingStep }));
        } else {
          this.messages = [...this.messages.slice(0, -1), { ...last, workingStep }];
        }
        break;
      }
      case "command":
        this.#appendShown(this.#fromEvent("assistant", { text: event.markdown, ephemeral: true }), event.local);
        break;
      case "component":
        this.#appendShown(this.#fromEvent("interaction", { ephemeral: true, interaction: shownComponent(event) }), event.local);
        break;
      case "usage":
        this.#appendShown(this.#fromEvent("usage", { ephemeral: true, usage: event.usage }), event.local);
        break;
      case "session_info":
        this.#appendLocal(
          this.#fromEvent("session_info", { ephemeral: true, currentSession: this.#labeled(event.session) }),
        );
        break;
      case "reloaded": {
        const text = reloadText(event);
        if (text) this.#appendLocal(this.#fromEvent("info", { text, ephemeral: true }));
        break;
      }
      case "notification":
        this.#breakStream();
        this.#append(this.#fromEvent("notification", { text: event.summary, result: event.status }));
        break;
      case "notice":
        this.#breakStream();
        if (event.key) {
          this.#append(this.#fromEvent("info", { text: t(NOTICE_TEXTS[event.key]), result: event.level, ephemeral: true }));
          break;
        }
        this.#append(this.#fromEvent("notice", { text: event.text, toolName: event.name, result: event.level }));
        break;
      case "mods":
        if (this.#attaching) this.#arrivingMods = event.state;
        else this.mods.applyState(event.state);
        break;
      case "commands":
        if (this.capabilities) this.capabilities = { ...this.capabilities, commands: event.commands };
        break;
      case "mod_toast":
        this.mods.toast(event.plugin, event.text, event.timeoutMs);
        break;
      case "mod_notify":
        notifier.book(event.notice, this, (title, text) => this.mods.toast(event.notice.plugin, joined(title, text), null));
        break;
      case "mod_notify_cancel":
        notifier.cancel(event.source, event.key);
        break;
      case "mod_invalidate":
        this.mods.invalidate(event.instances);
        break;
      case "mod_tree":
        this.mods.receive(event.rid, event.component, event.instanceId, event.drawn);
        break;
      case "mod_reply":
        this.mods.reply(event.rid, event.answer);
        break;
      case "mod_request":
        void this.mods.answer(event.request);
        break;
      case "mod_focus":
        this.mods.focus(event.component, event.instanceId, event.plugin, event.key);
        break;
      case "mod_scroll":
        this.mods.scroll(event.component, event.instanceId, event.offset, event.followEnd);
        break;
      case "session_message":
      case "plugin_message":
        this.#breakStream();
        this.#append(this.#fromEvent(event.type, { text: event.text, toolName: event.name, toolChat: event.chat }));
        break;
      case "scheduled_message":
        this.#breakStream();
        this.#append(this.#fromEvent("scheduled_message", { text: event.text }));
        break;
      case "agent_report":
        this.#breakStream();
        this.#append(this.#fromEvent("agent_report", { text: event.text, toolName: event.name }));
        break;
      case "agent":
        this.#breakStream();
        this.#append(
          this.#fromEvent("agent", {
            text: event.description ?? "",
            toolName: event.subagentType,
            toolUseId: event.id,
            agentRun: { model: event.model, effort: event.effort, agent: event.agent, account: event.account },
          }),
        );
        break;
      case "program":
        if (this.messages.some((item) => item.role === "program" && item.toolUseId === event.id)) {
          this.messages = this.messages.map((item) =>
            item.role === "program" && item.toolUseId === event.id ? { ...item, text: event.description ?? item.text } : item,
          );
          break;
        }
        this.#breakStream();
        this.#append(this.#fromEvent("program", { toolName: event.name, toolUseId: event.id, text: event.description ?? "" }));
        break;
      case "task_running":
        if (event.id && event.task) this.taskTools.set(event.task, event.id);
        if (event.id && !this.backgroundToolIds.includes(event.id)) {
          this.backgroundTasks = [
            ...this.backgroundTasks,
            {
              id: event.id,
              agentId: event.agent ? event.task : null,
              startedAt: this.#eventAt,
              description: event.description,
              tokens: event.tokens,
              toolUses: event.toolUses,
              durationMs: event.durationMs,
            },
          ];
        }
        break;
      case "task_progress":
        this.backgroundTasks = this.backgroundTasks.map((task) =>
          task.id === event.id ? { ...task, tokens: event.tokens, toolUses: event.toolUses, durationMs: event.durationMs } : task,
        );
        break;
      case "agent_result": {
        const agentId = event.id;
        if (agentId) {
          if (event.status !== AGENT_LAUNCHED) {
            this.backgroundTasks = this.backgroundTasks.filter((task) => task.id !== agentId);
          }
          this.messages = this.messages.map((item) =>
            item.toolUseId === agentId
              ? {
                  ...item,
                  agentResult: {
                    status: event.status,
                    durationMs: event.durationMs,
                    tokens: event.tokens,
                    toolUses: event.toolUses,
                  },
                }
              : item,
          );
        }
        break;
      }
      case "thinking_tokens": {
        const thought = event.final ? this.#lastThought() : this.#openThought();
        if (thought) thought.thinkingTokens = event.tokens;
        break;
      }
      case "thinking_time": {
        const thought = this.#openThought() ?? this.messages.at(-1);
        if (thought?.role === "thinking") thought.durationMs = (thought.durationMs ?? 0) + event.ms;
        break;
      }
      case "hook":
        this.#breakStream();
        this.#append(this.#fromEvent("hook", hookFields(event)));
        break;
      case "tool_use":
        this.#breakStream();
        this.#append(this.#toolRow(event));
        break;
      case "workflow":
        this.#onWorkflow(event.id, event.run);
        break;
      case "calls":
        this.calls = event.calls;
        break;
      case "scheduled":
        this.scheduled = event.items;
        break;
      case "tool_result":
        this.messages = this.#answered(this.messages, event);
        break;
      case "file_change":
        this.#breakStream();
        this.#append(this.#fromEvent("file_change", fileChangeFields(event)));
        break;
      case "shared":
        this.#breakStream();
        this.#append(this.#fromEvent("shared", { toolUseId: event.id, files: event.files }));
        break;
      case "media": {
        this.#breakStream();
        const { generated } = event;
        const row = this.messages.find((item) => item.role === "media" && item.toolUseId === event.id);
        if (row) this.messages = this.messages.map((item) => (item === row ? { ...item, generated } : item));
        else this.#append(this.#fromEvent("media", { toolUseId: event.id, generated }));
        if (!event.replay && generated.kind === "image" && this.takesAttachments && generated.files.length === 1) {
          this.addSharedAttachments(generated.files.map((path) => ({ path, name: fileNameOf(path) })));
        }
        break;
      }
      case "compacting":
        this.compacting = true;
        break;
      case "compacting_ended":
        this.compacting = false;
        break;
      case "status":
        if (!(this.#interrupting && event.kind === "retrying")) {
          const rested = this.#resting;
          this.streamStatus = event.kind === "ok" ? null : event.kind;
          this.apiRetry = event.retry;
          if (event.kind === WAITING_STATUS) this.#answering = !event.resting;
          else if (rested && this.#optimisticChipId !== null) this.#unshowOptimistic(this.#optimisticChipId);
        }
        break;
      case "activity":
        this.activity = event.state;
        this.resident = event.resident;
        if (isBusyActivity(event.state)) this.#adoptAccount(event.account);
        break;
      case "generation":
        this.adoptGeneration(event);
        break;
      case "agent_state":
        this.agentState = event.state;
        if (event.state.status === "ready") this.agentStarted = true;
        if (event.state.sessionId) this.sessionId = event.state.sessionId;
        if (event.state.status === "auth" || event.state.status === "error") this.transcriptLoading = false;
        break;
      case "history": {
        const rows = this.#rowsOf(event.items.map(parseSessionMessage), this.sessionId ?? "", this.projectKey);
        this.messages = inPlaceOf(this.messages, rows);
        this.#transcriptOwner = this.sessionId;
        this.#breakStream();
        this.#setPaging(event.startIndex, !event.hasMore, null, null);
        this.transcriptPaging = false;
        this.transcriptLoading = this.#attaching || this.#awaitingHistory();
        break;
      }
      case "stop":
        this.#breakStream();
        this.#append(this.#fromEvent("api_error", { text: agentStopText(event.reason), result: event.severity }));
        break;
      case "terminal_opened":
        void listTerminals().then((listed) => {
          if (listed) terminalTabs.openLocal(event.session);
        });
        break;
      case "compact":
        this.#breakStream();
        this.messages = [this.#fromEvent("compact", { compact: compactOf(event) })];
        this.compacting = false;
        this.#earlierPrompts = [];
        this.#setPaging(0, true, event.earlier, null);
        this.transcriptPaging = false;
        break;
      case "compact_summary":
        this.messages = this.messages.map((item) =>
          item.role === "compact" && item.compact ? { ...item, compact: compactOf(event) } : item,
        );
        if (this.#segment === null && event.earlier) this.earlierCompaction = event.earlier;
        break;
      case "todos":
        this.todos = event.items;
        break;
      case "task":
        this.#upsertTodo(event.id, event.content, event.status);
        break;
      case "queued":
        if (event.id) {
          this.#requeueLost([event.id]);
          this.#unacked.delete(event.id);
          if (!this.#waitsForNothing(event.text)) this.#unshowOptimistic(event.id);
        }
        if (!event.replay && event.id && !this.#sent.has(event.id) && !this.queue.some((item) => item.id === event.id)) {
          this.#sent.add(event.id);
          if (this.#takenAtOnce(event.text)) {
            this.#silent.add(event.id);
            this.#showSent(event.id, this.#sentRow(event.text, []));
          }
          this.queue = [...this.queue, { id: event.id, text: event.text, attachments: [], upload: null, quickReply: null }];
        }
        break;
      case "queue":
        this.quickReply = event.quickReply;
        this.#applyQueueSnapshot(event.items);
        break;
      case "quick_reply":
        this.#onQuickReply(event.ids, event.uuid, event.text);
        break;
      case "dequeued":
        this.#dropReplaced(event.replaced);
        if (event.dropped) {
          this.#takeLost(event.ids);
          this.#forgetQueued(...event.ids);
        } else {
          this.#restoreLost(event.ids);
          this.#onDequeued(event.ids, event.text, event.ts, event.uuid, event.replies, event.quickReply);
        }
        break;
      case "taken":
        this.#dropReplaced(event.replaced);
        this.#restoreLost(event.ids);
        this.#onDequeued(event.ids, event.text, event.ts, null, event.replies, event.quickReply);
        break;
      case "requeued":
        this.#onRequeued(event.ids);
        break;
      case "shell_output":
        this.#onShellOutput(event.stream, event.text);
        break;
      case "shell_exit":
        this.#onShellExit(event.prompt);
        break;
      case "tail":
        this.#onTail(event.items.map(parseSessionMessage));
        break;
      case "history_chunk":
        this.#onHistoryChunk(event.sessionId, {
          items: event.items.map(parseSessionMessage),
          startIndex: event.startIndex,
          hasMore: event.hasMore,
          earlier: event.earlier,
          earlierPrompts: event.earlierPrompts,
        });
        break;
      case "context":
        this.contextTokens = event.contextTokens;
        this.contextWindow = event.contextWindow;
        this.mediaBytes = event.mediaBytes;
        break;
      case "compact_limit":
        if (this.capabilities) {
          this.capabilities = {
            ...this.capabilities,
            models: this.capabilities.models.map((item) =>
              item.id === event.model || item.resolvedModel === event.model
                ? { ...item, compactAt: event.compactAt, contextWindow: event.contextWindow ?? item.contextWindow }
                : item,
            ),
          };
        }
        break;
      case "cache":
        this.promptCache = event.cache;
        break;
      case "anchor": {
        const target = this.#assistantId;
        if (target !== null) {
          this.messages = this.messages.map((item) => (item.id === target ? { ...item, uuid: event.uuid } : item));
        }
        break;
      }
      case "retract":
        this.#breakStream();
        this.messages = withoutRows(this.messages, new Set(event.uuids), new Set(event.tools));
        break;
      case "rate_limit":
        liveLimits.set(this.environmentId, this.effectiveAccount, event.windows);
        break;
      case "session_started":
        this.#bindSession(event.sessionId);
        break;
      case "result":
        this.#breakStream();
        this.#bindSession(event.sessionId ?? this.sessionId);
        break;
      case "done":
        if (this.streaming && !event.replay) this.#readAloud();
        if (!event.replay) {
          this.#askedHere = false;
          this.mods.settled();
        }
        if (this.streaming && settings.notifyTaskDone && !event.replay) {
          void notifier.notify(
            t("NOTIF_TASK_DONE", this.assistantName),
            this.messages
              .filter((item) => item.role === "assistant")
              .at(-1)
              ?.text.split("\n")
              .find((line) => line.trim())
              ?.slice(0, NOTIFICATION_BODY_LENGTH) ?? null,
            this,
          );
        }
        this.#resetStreaming();
        this.#flushHeld();
        this.#interrupting = false;
        this.#dropUnborn();
        this.#pumpQueue();
        if (this.#reloadOnDone && !this.streaming) {
          this.#reloadOnDone = false;
          void this.#reloadConversation();
        } else {
          void this.#indexLive();
        }
        break;
      case "attached": {
        this.#attaching = false;
        this.#flushOutbox();
        if (this.#arrivingMods) this.mods.applyState(this.#arrivingMods);
        this.#arrivingMods = null;
        const arrival = this.#arrival;
        const { channel } = this.#socket;
        void tick()
          .then(() => this.mods.whenDrawn())
          .then(() => {
            if (arrival !== this.#arrival || channel !== this.#socket.channel) return;
            this.arriving = false;
            this.#thaw();
            this.#settling = null;
            this.transcriptLoading = this.#awaitingHistory();
            if (this.sessionId && !this.agent && this.#transcriptOwner !== this.sessionId) this.#recoverTranscript();
          });
        break;
      }
      case "interrupted":
        this.#interrupting = false;
        this.#breakStream();
        this.#dropFrames();
        this.messages = this.messages.filter(
          (item) => !(item.role === "interaction" && item.interaction && isPending(item.interaction)),
        );
        this.#append(this.#fromEvent("interrupted"));
        this.streaming = false;
        this.compacting = false;
        this.streamStatus = null;
        break;
      case "error": {
        this.#resetStreaming();
        const unanswered = this.messages.at(-1);
        if (unanswered?.role === "user") {
          this.messages = [...this.messages.slice(0, -1), { ...unanswered, sendStatus: "error" as const }];
        }
        this.#flushHeld();
        break;
      }
      case "api_error":
        this.#breakStream();
        this.#dropFrames();
        this.streamStatus = null;
        this.#append(
          this.#fromEvent("api_error", { text: failureText(event), result: event.severity, resume: event.resume, uuid: event.uuid }),
        );
        break;
      case "interaction_request":
        if (this.messages.some((item) => item.interaction?.requestId === event.requestId)) {
          this.#updateInteraction(event.requestId, (data) => ({ ...data, resolved: null, submitted: false, declined: false, dismissedBy: null }));
        } else {
          this.#breakStream();
          const data = requestedInteraction(event);
          if (event.mod) this.mods.seed("AskUserQuestion", event.mod.instanceId, event.mod.drawn);
          const toolUseId = event.toolUseId;
          const asked = this.#fromEvent("interaction", {
            text: event.input ?? "",
            toolName: event.toolName,
            toolUseId,
            interaction: data,
          });
          this.messages = [
            ...this.messages.filter((item) => !(item.role === "tool" && item.toolUseId === toolUseId)),
            asked,
          ];
          const askTitle = t(AWAITING_TITLES[event.awaiting], this.assistantName);
          const askBody = this.#notificationBody(event.kind, event.blocks, event.toolName, event.input, data.title, event.summary);
          if (!event.replay) this.#announceAsk(asked.id, askTitle);
          if (settings.notifyInteraction && !event.replay) {
            void notifier.notify(
              askTitle,
              askBody,
              this,
              event.options.flatMap((option) => {
                const label = option.quick ? optionNotificationLabel(option) : null;
                return label === null ? [] : [{ label, requestId: event.requestId, optionId: option.id }];
              }),
            );
          }
        }
        break;
      case "interaction_resolved":
        this.#updateInteraction(event.requestId, (data) => {
          if (data.kind === "component") {
            if (data.submitted || data.declined) return data;
            return {
              ...data,
              submitted: true,
              declined: event.dismissed,
              values: event.values ?? data.values,
            };
          }
          return data.resolved === null ? { ...data, resolved: event.optionId ?? "" } : data;
        });
        break;
      case "closed":
        this.#attaching = false;
        this.arriving = false;
        this.#arrivingMods = null;
        this.#thaw();
        this.#settling = null;
        this.transcriptLoading = false;
        this.#abandonPage();
        this.#sideAssistantId = null;
        this.#setLostAside();
        this.connection = "disconnected";
        if (this.streaming || this.calls.running.length || this.calls.waiting.length) this.#cutChannel ??= this.#socket.channel;
        this.streaming = false;
        this.#flushHeld();
        this.#sides = Object.fromEntries(
          Object.entries(this.#sides).map(([key, side]) => [key, { ...side, streaming: false }]),
        );
        break;
    }
  }
}

