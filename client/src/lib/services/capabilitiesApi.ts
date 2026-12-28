import { MEDIA_KINDS, type MediaKind } from "$lib/data/chatModels";
import { CLIENT_CAPABILITIES } from "$lib/data/clientCapabilities";
import { SEPARATOR } from "$lib/data/format";
import { http, type HttpClient } from "./http";
import { CONNECT_TIMEOUT_MS } from "./socket";

export interface LabeledOption {
  id: string;
  label: string;
}

export interface AccountOption extends LabeledOption {
  provider: boolean;
}

export interface CommandOption {
  name: string;
  description: string;
  kind: string;
  requireConfirmation: boolean;
  argumentHint: string;
  aliases: string[];
}

type CommandShape = Pick<CommandOption, "name" | "argumentHint">;

export const takesArguments = (command: Pick<CommandOption, "argumentHint">): boolean => command.argumentHint !== "";

export const commandText = (command: CommandShape): string =>
  takesArguments(command) ? `/${command.name} ` : `/${command.name}`;

export interface McpTool {
  name: string;
  description: string;
  group: string | null;
  groupDescription: string | null;
}

export interface FastMode {
  state: string;
  disabledReason: string | null;
}

export interface ModelOption {
  id: string;
  label: string;
  description: string;
  resolvedModel: string;
  effortLevels: string[];
  ultracode: boolean;
  contextWindow: number | null;
  compactAt: number | null;
  compactSet: boolean;
  fastMode: boolean;
  autoMode: boolean;
}

export interface MediaOption {
  name: string;
  values: string[];
}

export interface MediaModelOption extends LabeledOption {
  options: MediaOption[];
  reference: boolean;
  price: number | null;
  prices: Record<string, number>;
}

export interface CapabilitiesDefaults {
  permissionMode: string;
  effort: string;
  model: string;
  account: string;
}

export interface Capabilities extends VersionInfo {
  permissionModes: LabeledOption[];
  models: ModelOption[];
  mediaModels: Record<MediaKind, MediaModelOption[]>;
  subagentEfforts: string[];
  mediaLimit: number | null;
  packSchema: number | null;
  git: boolean;
  videoStills: boolean;
  mediaStreams: boolean;
  audioCovers: boolean;
  fileInfo: boolean;
  remoteFiles: boolean;
  renditionLimit: number | null;
  outputStyles: string[];
  fastMode: FastMode;
  colors: string[];
  commands: CommandOption[];
  accounts: AccountOption[];
  signedOut: LabeledOption[];
  mcpTools: McpTool[];
  defaults: CapabilitiesDefaults;
}

export interface VersionInfo {
  serverVersion: string | null;
  boot: string | null;
  supportedApp: string | null;
  cliVersion: string | null;
  supportedCli: string | null;
  sharedScheme: string;
  gated: boolean;
  authorized: boolean;
  publicUrl: string | null;
  exposeMode: string | null;
  sdkVersion: string | null;
}

interface VersionWire {
  version?: string;
  boot?: string;
  supported_app?: string;
  cli_version?: string;
  supported_cli?: string;
  shared_scheme?: string;
  exposure?: { gated?: boolean; authorized?: boolean; public_url?: string | null; mode?: string | null };
  sdk?: { version?: string | null };
}

interface ModelWire {
  id?: string;
  label?: string;
  description?: string;
  resolved_model?: string;
  effort_levels?: string[];
  ultracode?: boolean;
  context_window?: number | null;
  compact_at?: number | null;
  compact_set?: boolean;
  fast_mode?: boolean;
  auto_mode?: boolean;
}

export interface CommandWire {
  name?: string;
  description?: string;
  kind?: string;
  require_confirmation?: boolean;
  argument_hint?: string;
  aliases?: string[];
}

interface CapabilitiesWire extends VersionWire {
  permission_modes?: Array<{ id?: string; label?: string }>;
  models?: ModelWire[];
  media_models?: Partial<Record<MediaKind, MediaModelOption[]>>;
  subagent_efforts?: string[];
  media_limit?: number;
  pack_schema?: number;
  git?: boolean;
  video_stills?: boolean;
  media_streams?: boolean;
  audio_covers?: boolean;
  file_info?: boolean;
  remote_files?: boolean;
  rendition_limit?: number;
  output_styles?: string[];
  fast_mode?: { state?: string; disabled_reason?: string | null };
  colors?: string[];
  commands?: CommandWire[];
  accounts?: Array<{ id?: string; label?: string; provider?: boolean }>;
  signed_out?: LabeledOption[];
  defaults?: { permission_mode?: string; effort?: string; model?: string; account?: string };
  mcp_tools?: Array<{ name?: string; description?: string; group?: string; group_description?: string }>;
}

const toVersion = (data: VersionWire): VersionInfo => ({
  serverVersion: data.version ?? null,
  boot: data.boot ?? null,
  supportedApp: data.supported_app ?? null,
  cliVersion: data.cli_version ?? null,
  supportedCli: data.supported_cli ?? null,
  sharedScheme: data.shared_scheme ?? "",
  gated: data.exposure?.gated === true,
  authorized: data.exposure?.authorized !== false,
  publicUrl: data.exposure?.public_url ?? null,
  exposeMode: data.exposure?.mode ?? null,
  sdkVersion: data.sdk?.version ?? null,
});

export const toCommands = (raw: CommandWire[] | undefined): CommandOption[] =>
  (raw ?? [])
    .filter((command) => command.name)
    .map((command) => ({
      name: command.name!,
      description: command.description ?? "",
      kind: command.kind ?? "prompt",
      requireConfirmation: command.require_confirmation === true,
      argumentHint: command.argument_hint ?? "",
      aliases: command.aliases ?? [],
    }));

const toOptions = (raw: Array<{ id?: string; label?: string }> | undefined): LabeledOption[] =>
  (raw ?? []).filter((option) => option.id).map((option) => ({ id: option.id!, label: option.label ?? option.id! }));

export const optionLabel = (options: LabeledOption[] | undefined, id: string): string =>
  options?.find((option) => option.id === id)?.label ?? id;

export const accountLabel = (capabilities: Capabilities | null | undefined, id: string): string =>
  optionLabel([...(capabilities?.accounts ?? []), ...(capabilities?.signedOut ?? [])], id);

export const signedOutAccount = (capabilities: Capabilities | null | undefined, id: string): LabeledOption | null =>
  capabilities?.signedOut.find((account) => account.id === id) ?? null;

export const modelLabel = (models: ModelOption[] | undefined, id: string): string => {
  const chosen = models?.find((model) => model.id === id);
  if (!chosen) return id;
  return chosen.resolvedModel && chosen.resolvedModel !== id ? `${chosen.label}${SEPARATOR}${chosen.resolvedModel}` : chosen.label;
};

export const servedModel = (capabilities: Capabilities | null, model: string): string =>
  !capabilities?.models.length || capabilities.models.some((item) => item.id === model)
    ? model
    : capabilities.defaults.model;

export const effortLevelsFor = (capabilities: Capabilities | null, model: string): string[] =>
  capabilities?.models.find((item) => item.id === model)?.effortLevels ?? [];

export const ultracodeFor = (capabilities: Capabilities | null, model: string): boolean =>
  capabilities?.models.find((item) => item.id === model)?.ultracode ?? false;

export const commandToken = (text: string): string | null => {
  const body = text.trimStart();
  if (!body.startsWith("/")) return null;
  const token = body.slice(1).split(/\s/, 1)[0];
  return body.length > token.length + 1 && /\s/.test(body[token.length + 1]) ? null : token;
};

export const commandIn = (commands: CommandOption[], text: string): CommandOption | null => {
  const body = text.trim();
  if (!body.startsWith("/")) return null;
  const token = body.slice(1).split(/\s+/)[0].toLowerCase();
  if (!token) return null;
  return (
    commands.find(
      (command) =>
        command.name.toLowerCase() === token ||
        command.aliases.some((alias) => alias.toLowerCase() === token),
    ) ?? null
  );
};

export const contextLimitFor = (
  capabilities: Capabilities | null,
  model: string,
  autoCompact: boolean,
  compactWindow: number | null,
): number | null => {
  const found = capabilities?.models.find((item) => item.id === model);
  const window = found?.contextWindow ?? null;
  if (window === null || !autoCompact) return window;
  return found?.compactAt ?? (compactWindow !== null ? Math.min(window, compactWindow) : window);
};

export const createCapabilitiesApi = (http: HttpClient) => ({
  async versionInfo(): Promise<VersionInfo | null> {
    const data = await http.get<VersionWire>("/health", undefined, CONNECT_TIMEOUT_MS);
    return data && toVersion(data);
  },

  async capabilities(account = ""): Promise<Capabilities | null> {
    const data = await http.get<CapabilitiesWire>("/capabilities", {
      capabilities: CLIENT_CAPABILITIES.join(","),
      ...(account ? { account } : {}),
    });
    if (!data) return null;
    return {
      permissionModes: toOptions(data.permission_modes),
      models: (data.models ?? [])
        .filter((model) => model.id)
        .map((model) => ({
          id: model.id!,
          label: model.label ?? model.id!,
          description: model.description ?? "",
          resolvedModel: model.resolved_model ?? "",
          effortLevels: model.effort_levels ?? [],
          ultracode: model.ultracode === true,
          contextWindow: model.context_window ?? null,
          compactAt: model.compact_at ?? null,
          compactSet: model.compact_set === true,
          fastMode: model.fast_mode === true,
          autoMode: model.auto_mode === true,
        })),
      mediaModels: Object.fromEntries(MEDIA_KINDS.map((kind) => [kind, data.media_models?.[kind] ?? []])) as Record<MediaKind, MediaModelOption[]>,
      subagentEfforts: data.subagent_efforts ?? [],
      mediaLimit: data.media_limit ?? null,
      packSchema: data.pack_schema ?? null,
      git: data.git !== false,
      videoStills: data.video_stills === true,
      mediaStreams: data.media_streams === true,
      audioCovers: data.audio_covers === true,
      fileInfo: data.file_info === true,
      remoteFiles: data.remote_files === true,
      renditionLimit: data.rendition_limit ?? null,
      outputStyles: data.output_styles ?? [],
      fastMode: {
        state: data.fast_mode?.state ?? "off",
        disabledReason: data.fast_mode?.disabled_reason ?? null,
      },
      colors: data.colors ?? [],
      commands: toCommands(data.commands),
      accounts: (data.accounts ?? [])
        .filter((option) => option.id)
        .map((option) => ({
          id: option.id!,
          label: option.label ?? option.id!,
          provider: option.provider === true,
        })),
      signedOut: data.signed_out ?? [],
      mcpTools: (data.mcp_tools ?? [])
        .filter((tool) => tool.name)
        .map((tool) => ({
          name: tool.name!,
          description: tool.description ?? "",
          group: tool.group ?? null,
          groupDescription: tool.group_description ?? null,
        })),
      defaults: {
        permissionMode: data.defaults?.permission_mode ?? "",
        effort: data.defaults?.effort ?? "",
        model: data.defaults?.model ?? "",
        account: data.defaults?.account ?? "",
      },
      ...toVersion(data),
    };
  },
});

export const capabilitiesApi = createCapabilitiesApi(http);
