import { authWire, type AuthInput } from "$lib/data/auth";
import type { McpConfig } from "$lib/data/installRequest";
import { usageOf, usageSourcesOf, type Usage, type UsageSources } from "$lib/data/usageWindows";
import { backend, baseUrlOf, type Profile } from "./backend.svelte";
import { http, type HttpClient } from "./http";

export interface Plugin {
  name: string;
  marketplace: string | null;
  version: string | null;
  latest: string | null;
  scope: string | null;
  enabled: boolean;
  description: string | null;
  mod: boolean;
  options: boolean;
  saved: boolean;
  local: boolean;
  icon: string | null;
  needsCli: string | null;
  requires: PluginNeed[];
}

export interface PluginNeed {
  id: string;
  optional: boolean;
}

export const pluginKey = (plugin: Plugin) => `${plugin.name}@${plugin.marketplace}`;

export interface Marketplace {
  name: string;
  repo: string | null;
  autoUpdate: boolean;
}

export interface ChatMod {
  name: string;
  description: string | null;
  version: string | null;
  path: string;
  sessionId: string;
  installed: boolean;
}

export interface Extensions {
  plugins: Plugin[];
  marketplaces: Marketplace[];
  chatMods: ChatMod[];
  updates: Record<string, PluginUpdate>;
  marketplaceUpdates: Record<string, PluginUpdate>;
}

export interface PluginReview {
  hooks: string[];
  calls: string[];
  commands: string[];
  errors: string[];
}

export interface PluginOption {
  key: string;
  type: string | null;
  title: string;
  description: string | null;
  required: boolean;
  secret: boolean;
  multiple: boolean;
  min: number | null;
  max: number | null;
  value: string;
  default: string | null;
  choices: string[];
  configured: boolean;
}

export interface Skill {
  name: string;
  id: string;
  description: string | null;
  plugin: string | null;
  pluginName: string | null;
  enabled: boolean;
  server: string | null;
  root: string | null;
  files: string[] | null;
}

export interface McpServer {
  name: string;
  label: string;
  type: string | null;
  detail: string | null;
  enabled: boolean;
  source: string;
  oauth: boolean;
  signedIn: boolean;
  icon: string | null;
}

export interface Hook {
  event: string;
  matcher: string | null;
  condition: string | null;
  type: string | null;
  run: string | null;
  server: string | null;
  tool: string | null;
  blocksOnFailure: boolean | null;
  timeout: number | null;
  source: string;
  plugin: string | null;
  pluginName: string | null;
}

export interface McpLogin extends ActionResult {
  url: string | null;
}

export const MCP_USER_SOURCE = "user";

export interface CatalogPlugin {
  name: string;
  description: string | null;
  version: string | null;
  installed: boolean;
}

export const CUSTOM_KINDS = ["styles", "commands", "agents"] as const;

export type CustomKind = (typeof CUSTOM_KINDS)[number];

export const CUSTOM_SCOPES = ["user", "project"] as const;

export type CustomScope = (typeof CUSTOM_SCOPES)[number];

export const CUSTOM_BUILTIN = "builtin";

export const CUSTOM_PLUGIN = "plugin";

export interface Customization {
  name: string;
  description: string | null;
  source: string;
  plugin: string | null;
  pluginName: string | null;
  file: string | null;
  path: string | null;
  keepCodingInstructions: boolean | null;
  model: string | null;
  argumentHint: string | null;
  body: string | null;
}

export interface Customizations {
  styles: Customization[];
  commands: Customization[];
  agents: Customization[];
  folders: Record<CustomKind, Record<CustomScope, string | null>>;
  project: string | null;
}

export interface CustomizationDraft {
  scope: CustomScope;
  file: string | null;
  name: string;
  description: string;
  keepCodingInstructions: boolean;
  body: string;
}

export interface CustomizationSaved {
  ok: boolean;
  error: string | null;
  file: string | null;
}

export interface Memory {
  scope: string;
  name: string;
  description: string | null;
  limit: { lines: number; characters: number } | null;
}

export interface Memories {
  global: Memory[];
  project: Memory[];
}

export interface ActionResult {
  ok: boolean;
  message: string;
}

export interface ConnectorHandoff extends ActionResult {
  link: string | null;
}

export interface PluginChange extends ActionResult {
  held: number;
  updates: Record<string, PluginUpdate> | null;
  printed: string | null;
  notes: string[];
}

export interface PluginsUpdated extends PluginChange {
  plugins: string[];
}

export interface ActionOutcome extends ActionResult {
  status: number;
}


export interface ServiceComponent {
  name: string;
  status: string;
}

export interface ServiceIncident {
  name: string;
  impact: string;
  status: string;
  latest: string | null;
  updatedAt: string | null;
  shortlink: string | null;
}

export interface ServiceStatus {
  indicator: string;
  description: string;
  components: ServiceComponent[];
  incidents: ServiceIncident[];
  error: string | null;
}

export interface Prompts {
  user: string;
  commit: string;
  projects: Record<string, string>;
}

type Wire = Record<string, any>;

export type PluginUpdateStatus = "queued" | "updating" | "failed";

export interface PluginUpdate {
  status: PluginUpdateStatus;
  message: string;
}

export interface PluginFinished {
  plugin: string;
  ok: boolean;
  held: boolean;
  changed: boolean;
}

const UPDATE_STATUSES: PluginUpdateStatus[] = ["queued", "updating", "failed"];
const HOOK_CONTINUES = "continue";

export const parsePluginUpdates = (raw: unknown): Record<string, PluginUpdate> =>
  Object.fromEntries(
    Object.entries(raw && typeof raw === "object" ? (raw as Wire) : {}).map(([plugin, state]) => [
      plugin,
      {
        status: UPDATE_STATUSES.find((status) => status === state?.status) ?? "queued",
        message: typeof state?.message === "string" ? state.message : "",
      },
    ]),
  );

export const parsePluginFinished = (raw: unknown): PluginFinished[] =>
  Array.isArray(raw)
    ? raw
        .filter((item) => typeof item?.plugin === "string")
        .map((item) => ({
          plugin: item.plugin,
          ok: item.ok !== false,
          held: item.held === true,
          changed: item.changed !== false,
        }))
    : [];

const toAction = (data: Wire | null): ActionResult => ({
  ok: data?.ok === true,
  message: data?.message ?? "",
});

const heldOf = (data: Wire | null): number => (typeof data?.held === "number" ? data.held : 0);

const toPluginChange = (data: Wire | null): PluginChange => ({
  ...toAction(data),
  held: heldOf(data),
  updates: data?.updates ? parsePluginUpdates(data.updates) : null,
  printed: data?.printed || null,
  notes: Array.isArray(data?.notes) ? data.notes.filter((note: unknown) => typeof note === "string") : [],
});

export const createClaudeApi = (client: HttpClient, profile: () => Profile) => ({
  async usage(language: string, account: string | null = null): Promise<Usage | null> {
    const data = await client.get<Wire>("/claude/usage", {
      lang: language,
      ...(account ? { account } : {}),
    });
    return data ? usageOf(data) : null;
  },

  async usageSources(): Promise<UsageSources | null> {
    const data = await client.get<Wire>("/claude/usage/sources");
    return data ? usageSourcesOf(data) : null;
  },

  async status(): Promise<ServiceStatus | null> {
    const data = await client.get<Wire>("/claude/status");
    if (!data) return null;
    return {
      indicator: data.indicator ?? "none",
      description: data.description ?? "",
      components: (data.components ?? [])
        .filter((item: Wire) => item.name)
        .map((item: Wire) => ({ name: item.name, status: item.status ?? "operational" })),
      incidents: (data.incidents ?? [])
        .filter((item: Wire) => item.name)
        .map((item: Wire) => ({
          name: item.name,
          impact: item.impact ?? "none",
          status: item.status ?? "",
          latest: item.latest ?? null,
          updatedAt: item.updated_at ?? null,
          shortlink: item.shortlink ?? null,
        })),
      error: data.error ?? null,
    };
  },

  async prompts(): Promise<Prompts | null> {
    const data = await client.get<Wire>("/claude/prompts");
    if (!data) return null;
    const projects: Wire = data.projects && typeof data.projects === "object" ? data.projects : {};
    return {
      user: typeof data.user === "string" ? data.user : "",
      commit: typeof data.commit === "string" ? data.commit : "",
      projects: Object.fromEntries(
        Object.entries(projects).filter((entry): entry is [string, string] => typeof entry[1] === "string"),
      ),
    };
  },

  async setUserPrompt(text: string): Promise<boolean> {
    return (await client.put("/claude/prompt", { text })) !== null;
  },

  async setCommitPrompt(text: string): Promise<boolean> {
    return (await client.put("/claude/commit-prompt", { text })) !== null;
  },

  async setProjectPrompt(project: string, text: string): Promise<boolean> {
    return (await client.put("/claude/project-prompt", { project, text })) !== null;
  },

  async extensions(): Promise<Extensions | null> {
    const data = await client.get<Wire>("/claude/plugins");
    if (!data) return null;
    return {
      plugins: (data.plugins ?? [])
        .filter((item: Wire) => item.name)
        .map((item: Wire) => ({
          name: item.name,
          marketplace: item.marketplace ?? null,
          version: item.version ?? null,
          latest: item.latest ?? null,
          scope: item.scope ?? null,
          enabled: item.enabled !== false,
          description: item.description ?? null,
          mod: item.mod === true,
          options: item.options === true,
          saved: item.saved === true,
          local: item.local === true,
          icon: item.icon ?? null,
          needsCli: item.needs_cli ?? null,
          requires: (item.requires ?? [])
            .filter((need: Wire) => typeof need.id === "string")
            .map((need: Wire) => ({ id: need.id, optional: need.optional === true })),
        })),
      marketplaces: (data.marketplaces ?? [])
        .filter((item: Wire) => item.name)
        .map((item: Wire) => ({ name: item.name, repo: item.repo ?? null, autoUpdate: item.auto_update === true })),
      chatMods: (data.chat_mods ?? [])
        .filter((item: Wire) => item.name && item.path)
        .map((item: Wire) => ({
          name: item.name,
          description: item.description ?? null,
          version: item.version ?? null,
          path: item.path,
          sessionId: item.session_id ?? "",
          installed: item.installed === true,
        })),
      updates: parsePluginUpdates(data.updates),
      marketplaceUpdates: parsePluginUpdates(data.marketplace_updates),
    };
  },

  async pluginReview(plugin: string): Promise<PluginReview | null> {
    const data = await client.get<Wire>("/claude/plugins/review", { plugin });
    if (!data) return null;
    const strings = (key: string): string[] => (Array.isArray(data[key]) ? data[key].map(String) : []);
    return { hooks: strings("hooks"), calls: strings("calls"), commands: strings("commands"), errors: strings("errors") };
  },

  async pluginOptions(plugin: string): Promise<PluginOption[] | null> {
    const data = await client.get<Wire>("/claude/plugins/options", { plugin });
    if (!data) return null;
    return (data.fields ?? [])
      .filter((item: Wire) => item.key)
      .map((item: Wire) => ({
        key: item.key,
        type: item.type ?? null,
        title: item.title ?? item.key,
        description: item.description ?? null,
        required: item.required === true,
        secret: item.secret === true,
        multiple: item.multiple === true,
        min: typeof item.min === "number" ? item.min : null,
        max: typeof item.max === "number" ? item.max : null,
        value: item.value ?? "",
        default: item.default ?? null,
        choices: Array.isArray(item.choices) ? item.choices.map(String) : [],
        configured: item.configured === true,
      }));
  },

  async setPluginOptions(plugin: string, values: Record<string, string>): Promise<ActionResult> {
    return toAction(await client.put<Wire>("/claude/plugins/options", { plugin, values }));
  },

  async addLocalPlugin(path: string): Promise<PluginChange> {
    return toPluginChange(await client.post<Wire>("/claude/plugins/local", { path }));
  },

  async skills(cwd: string | null = null, refresh = false): Promise<Skill[] | null> {
    const data = await client.get<Wire[]>("/claude/skills", { ...(cwd ? { cwd } : {}), ...(refresh ? { refresh: "true" } : {}) });
    if (!Array.isArray(data)) return null;
    return data
      .filter((item) => item.name && item.id)
      .map((item) => ({
        name: item.name,
        id: item.id,
        description: item.description ?? null,
        plugin: item.plugin ?? null,
        pluginName: item.plugin_name ?? null,
        enabled: item.enabled !== false,
        server: item.server ?? null,
        root: item.root ?? null,
        files: Array.isArray(item.files) ? item.files : null,
      }));
  },

  mcpSkillFileUrl(server: string, uri: string, cwd: string | null = null): string {
    const query = new URLSearchParams({ server, uri, ...(cwd ? { cwd } : {}) });
    return `${baseUrlOf(profile())}/claude/skills/mcp-file?${query}`;
  },

  async skillFiles(plugin: string | null, skillId: string): Promise<string[]> {
    const data = await client.get<Wire>("/claude/skills/files", {
      skill: skillId,
      ...(plugin ? { plugin } : {}),
    });
    return data?.files ?? [];
  },

  async skillInstall(source: string, path: string, ref: string): Promise<ActionOutcome> {
    const result = await client.call<Wire>("POST", "/claude/skills/install", undefined, { source, path, ref });
    return { ...toAction(result.data), status: result.status };
  },

  skillFileUrl(plugin: string | null, skillId: string, file = "SKILL.md"): string {
    const base = baseUrlOf(profile());
    const pluginPart = plugin ? `&plugin=${encodeURIComponent(plugin)}` : "";
    return `${base}/claude/skills/file?skill=${encodeURIComponent(skillId)}${pluginPart}&file=${encodeURIComponent(file)}`;
  },

  async mcp(cwd: string | null = null): Promise<McpServer[] | null> {
    const data = await client.get<Wire[]>("/claude/mcp", cwd ? { cwd } : undefined);
    if (!Array.isArray(data)) return null;
    return data
      .filter((item) => item.name)
      .map((item) => ({
        name: item.name,
        label: item.label || item.name,
        type: item.type ?? null,
        detail: item.detail ?? null,
        enabled: item.enabled !== false,
        source: item.source || MCP_USER_SOURCE,
        oauth: item.oauth === true,
        signedIn: item.signed_in === true,
        icon: item.icon ?? null,
      }));
  },

  pluginIconUrl(plugin: Plugin): string | null {
    if (!plugin.icon) return null;
    const query = new URLSearchParams({ plugin: pluginKey(plugin), v: plugin.icon });
    return `${baseUrlOf(profile())}/claude/plugins/icon?${query}`;
  },

  mcpIconUrl(server: McpServer, cwd: string | null): string | null {
    if (!server.icon) return null;
    const query = new URLSearchParams({ name: server.name, v: server.icon, ...(cwd ? { cwd } : {}) });
    return `${baseUrlOf(profile())}/claude/mcp/icon?${query}`;
  },

  async hooks(cwd: string | null = null): Promise<Hook[] | null> {
    const data = await client.get<Wire[]>("/claude/hooks", cwd ? { cwd } : undefined);
    if (!Array.isArray(data)) return null;
    return data
      .filter((item) => item.event)
      .map((item) => ({
        event: item.event,
        matcher: item.matcher ?? null,
        condition: item.if ?? null,
        type: item.type ?? null,
        run: item.command ?? item.prompt ?? item.url ?? (item.input ? JSON.stringify(item.input, null, 2) : null),
        server: item.server ?? null,
        tool: item.tool ?? null,
        blocksOnFailure: item.on_failure == null ? null : item.on_failure !== HOOK_CONTINUES,
        timeout: typeof item.timeout === "number" ? item.timeout : null,
        source: item.source || MCP_USER_SOURCE,
        plugin: item.plugin ?? null,
        pluginName: item.plugin_name ?? null,
      }));
  },

  async mcpLogin(name: string, cwd: string | null): Promise<McpLogin> {
    const data = await client.post<Wire>("/claude/mcp/login", { name, cwd });
    return { ...toAction(data), url: data?.url ?? null };
  },

  async mcpLoginWait(name: string, cwd: string | null): Promise<boolean> {
    const data = await client.post<Wire>("/claude/mcp/login/wait", { name, cwd });
    return data?.signed_in === true;
  },

  async mcpLoginCallback(name: string, url: string): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/mcp/login/callback", { name, url }));
  },

  async mcpLoginCancel(name: string): Promise<void> {
    await client.post("/claude/mcp/login/cancel", { name });
  },

  async mcpSignOut(name: string, cwd: string | null): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/mcp/logout", { name, cwd }));
  },

  async mcpToggle(name: string, enabled: boolean): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/mcp/toggle", { name, enabled }));
  },

  async mcpAdd(name: string, target: string, transport: string, auth: AuthInput, env: string[]): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/mcp", { name, target, transport, auth: authWire(auth), env }));
  },

  async mcpAddConnector(name: string, url: string): Promise<ConnectorHandoff> {
    const data = await client.post<Wire>("/claude/mcp", { name, target: url, web: true });
    return { ...toAction(data), link: typeof data?.link === "string" ? data.link : null };
  },

  async mcpAddConfig(name: string, config: McpConfig): Promise<ActionOutcome> {
    const result = await client.call<Wire>("POST", "/claude/mcp/config", undefined, { name, config });
    return { ...toAction(result.data), status: result.status };
  },

  async mcpRemove(name: string): Promise<ActionResult> {
    return toAction(await client.delete<Wire>(`/claude/mcp/${encodeURIComponent(name)}`));
  },

  async pluginAction(action: string, plugin: string): Promise<PluginChange> {
    return toPluginChange(await client.post<Wire>("/claude/plugins/action", { action, plugin }));
  },

  async updateAllPlugins(): Promise<PluginsUpdated> {
    const data = await client.post<Wire>("/claude/plugins/update-all", {});
    return { ...toPluginChange(data), plugins: Array.isArray(data?.plugins) ? data.plugins : [] };
  },

  async reloadPlugins(force: boolean): Promise<number | null> {
    const data = await client.post<Wire>("/claude/plugins/reload", { force });
    return data ? heldOf(data) : null;
  },

  async updateAllMarketplaces(): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/marketplaces/update-all", {}));
  },

  async marketplaceAction(action: string, target: string): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/marketplaces/action", { action, target }));
  },

  async marketplaceAutoUpdate(name: string, enabled: boolean): Promise<ActionResult> {
    return toAction(await client.post<Wire>("/claude/marketplaces/auto-update", { name, enabled }));
  },

  async catalog(marketplace: string): Promise<CatalogPlugin[] | null> {
    const data = await client.get<Wire[]>(`/claude/marketplaces/${encodeURIComponent(marketplace)}/catalog`);
    if (!Array.isArray(data)) return null;
    return data
      .filter((item) => item.name)
      .map((item) => ({
        name: item.name,
        description: item.description ?? null,
        version: item.version ?? null,
        installed: item.installed === true,
      }));
  },

  async customizations(cwd: string | null = null): Promise<Customizations | null> {
    const data = await client.get<Wire>("/claude/customizations", cwd ? { cwd } : undefined);
    if (!data) return null;
    const parse = (kind: CustomKind): Customization[] =>
      (Array.isArray(data[kind]) ? data[kind] : [])
        .filter((item: Wire) => item.name && item.source)
        .map((item: Wire) => ({
          name: item.name,
          description: item.description ?? null,
          source: item.source,
          plugin: item.plugin ?? null,
          pluginName: item.plugin_name ?? null,
          file: item.file ?? null,
          path: item.path ?? null,
          keepCodingInstructions: typeof item.keep_coding_instructions === "boolean" ? item.keep_coding_instructions : null,
          model: item.model ?? null,
          argumentHint: item.argument_hint ?? null,
          body: item.body ?? null,
        }));
    const folders = (kind: CustomKind) =>
      Object.fromEntries(CUSTOM_SCOPES.map((scope) => [scope, data.folders?.[kind]?.[scope] ?? null])) as Record<
        CustomScope,
        string | null
      >;
    return {
      styles: parse("styles"),
      commands: parse("commands"),
      agents: parse("agents"),
      folders: Object.fromEntries(CUSTOM_KINDS.map((kind) => [kind, folders(kind)])) as Customizations["folders"],
      project: data.project ?? null,
    };
  },

  async saveCustomization(kind: CustomKind, draft: CustomizationDraft, cwd: string | null): Promise<CustomizationSaved> {
    const data = await client.put<Wire>(`/claude/customizations/${kind}`, {
      scope: draft.scope,
      cwd,
      file: draft.file,
      name: draft.name,
      description: draft.description,
      keep_coding_instructions: draft.keepCodingInstructions,
      body: draft.body,
    });
    return { ok: data?.ok === true, error: data?.error ?? null, file: data?.file ?? null };
  },

  async deleteCustomization(kind: CustomKind, scope: CustomScope, file: string, cwd: string | null): Promise<boolean> {
    return (await client.delete(`/claude/customizations/${kind}`, { scope, file, ...(cwd ? { cwd } : {}) })) !== null;
  },

  async memories(project: string | null): Promise<Memories | null> {
    const data = await client.get<Wire>("/claude/memories", project ? { project } : undefined);
    if (!data) return null;
    const parse = (key: string): Memory[] =>
      (data[key] ?? [])
        .filter((item: Wire) => item.scope && item.name)
        .map((item: Wire) => ({
          scope: item.scope,
          name: item.name,
          description: item.description ?? null,
          limit: item.limit ?? null,
        }));
    return { global: parse("global"), project: parse("project") };
  },

  memoryUrl(scope: string, project: string | null, name: string): string {
    const base = baseUrlOf(profile());
    return `${base}/claude/memories/file?scope=${encodeURIComponent(scope)}&name=${encodeURIComponent(name)}&project=${encodeURIComponent(project ?? "")}`;
  },

  async deleteMemory(scope: string, project: string | null, name: string): Promise<boolean> {
    return (
      (await client.delete("/claude/memories", { scope, name, project: project ?? "" })) !== null
    );
  },
});

export type ClaudeApi = ReturnType<typeof createClaudeApi>;

export const claudeApi = createClaudeApi(http, () => backend.active);
