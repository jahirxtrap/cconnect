import { activeScope } from "$lib/app/activeScope.svelte";
import { navigation } from "$lib/app/navigation.svelte";
import { NAV_SCREENS } from "$lib/app/screens";
import { chatListFor } from "$lib/data/chatList.svelte";
import { projectLabel, projectNameOf, type SessionInfo } from "$lib/data/models";
import { rankLabel } from "$lib/data/textMatch";
import { t } from "$lib/i18n/index.svelte";
import { isNumbered, shortcuts } from "$lib/platform/shortcuts.svelte";
import { panes } from "$lib/screens/chat/panes.svelte";
import { SETTINGS_SECTIONS } from "$lib/screens/settings/sections";
import { backend, openableIn } from "$lib/services/backend.svelte";
import type { IconSource } from "$lib/ui/icons";

export type CommandGroup = "action" | "screen" | "chat" | "project" | "settings";

export interface Command {
  id: string;
  group: CommandGroup;
  label: string;
  detail?: string | null;
  hint?: string;
  icon?: IconSource;
  run: () => void;
}

const sessionLabel = (session: SessionInfo) =>
  session.title?.trim() || session.preview?.trim() || t("NEW_CHAT");

export const collectCommands = (): Command[] => {
  const scope = activeScope();
  const scopes = scope === "global" ? ["global" as const] : [scope, "global" as const];
  const list = chatListFor(backend.active);
  const projects = list?.projects ?? [];
  const inScope = (projectKey: string | null | undefined) => openableIn(backend.active, projectKey);

  const runnable = shortcuts.available(scopes).filter((shortcut) => !isNumbered(shortcut));
  const actions: Command[] = runnable.map((shortcut) => ({
    id: `action:${shortcut.id}`,
    group: "action",
    label: t(shortcut.label),
    hint: shortcuts.hint(shortcut.id),
    run: () => shortcuts.run(shortcut.id, scopes),
  }));

  const screens: Command[] = NAV_SCREENS.filter((screen) => !screen.route || navigation.reaches(screen.route)).map((screen) => ({
    id: `screen:${screen.kind}`,
    group: "screen",
    label: t(screen.screenLabel ?? screen.label),
    icon: screen.screenIcon ?? screen.icon,
    run: screen.open,
  }));

  const sections: Command[] = (navigation.reaches("/settings") ? SETTINGS_SECTIONS : []).filter((section) => section.id !== "claude").map((section) => ({
    id: `settings:${section.id}`,
    group: "settings",
    label: t(section.label),
    icon: section.icon,
    run: () => navigation.openSettings(section.id === "general" ? null : section.id),
  }));

  const chats: Command[] = (list?.sessions ?? []).filter((session) => inScope(session.projectKey)).map((session) => ({
    id: `chat:${session.sessionId}`,
    group: "chat",
    label: sessionLabel(session),
    detail: session.projectKey
      ? projectNameOf(projects, session.projectKey, session.path)
      : null,
    run: () => {
      panes.openSession(session);
      navigation.navigate("/");
    },
  }));

  const projectCommands: Command[] = projects.filter((project) => inScope(project.projectKey)).map((project) => ({
    id: `project:${project.projectKey}`,
    group: "project",
    label: projectLabel(project),
    detail: project.path,
    run: () => panes.focusedChat.selectHistoryProject(project.projectKey),
  }));

  return [...actions, ...screens, ...chats, ...projectCommands, ...sections];
};

export const filterCommands = (commands: Command[], query: string): Command[] => {
  if (!query.trim()) return commands;
  return commands
    .map((command) => ({ command, score: rankLabel(command.label, query) }))
    .filter((entry) => entry.score >= 0)
    .sort((a, b) => a.score - b.score)
    .map((entry) => entry.command);
};
