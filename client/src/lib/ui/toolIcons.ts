import AlarmClock from "@lucide/svelte/icons/alarm-clock";
import ArrowRightLeft from "@lucide/svelte/icons/arrow-right-left";
import Bell from "@lucide/svelte/icons/bell";
import BellRing from "@lucide/svelte/icons/bell-ring";
import BookOpen from "@lucide/svelte/icons/book-open";
import Bookmark from "@lucide/svelte/icons/bookmark";
import Bot from "@lucide/svelte/icons/bot";
import Braces from "@lucide/svelte/icons/braces";
import CalendarClock from "@lucide/svelte/icons/calendar-clock";
import ClipboardCheck from "@lucide/svelte/icons/clipboard-check";
import Code from "@lucide/svelte/icons/code";
import FilePen from "@lucide/svelte/icons/file-pen";
import FileText from "@lucide/svelte/icons/file-text";
import GitBranch from "@lucide/svelte/icons/git-branch";
import Globe from "@lucide/svelte/icons/globe";
import Lightbulb from "@lucide/svelte/icons/lightbulb";
import ListChecks from "@lucide/svelte/icons/list-checks";
import MessageSquareText from "@lucide/svelte/icons/message-square-text";
import Palette from "@lucide/svelte/icons/palette";
import RadioTower from "@lucide/svelte/icons/radio-tower";
import Search from "@lucide/svelte/icons/search";
import Signpost from "@lucide/svelte/icons/signpost";
import Send from "@lucide/svelte/icons/send";
import SquareTerminal from "@lucide/svelte/icons/square-terminal";
import Trash2 from "@lucide/svelte/icons/trash-2";
import Unplug from "@lucide/svelte/icons/unplug";
import Wand from "@lucide/svelte/icons/wand";
import Workflow from "@lucide/svelte/icons/workflow";
import Wrench from "@lucide/svelte/icons/wrench";
import { WaitingIcon, type IconSource } from "./icons";

const TOOL_ICONS: Record<string, IconSource> = {
  Bash: SquareTerminal,
  BashOutput: SquareTerminal,
  KillShell: SquareTerminal,
  Monitor: SquareTerminal,
  PowerShell: SquareTerminal,
  TaskOutput: SquareTerminal,
  TaskStop: SquareTerminal,
  Execute: SquareTerminal,
  Read: FileText,
  Grep: Search,
  Glob: Search,
  ToolSearch: Search,
  searchTools: Search,
  describeTool: BookOpen,
  Search: Search,
  WebFetch: Globe,
  WebSearch: Globe,
  Fetch: Globe,
  Skill: Wand,
  LSP: Braces,
  Script: Code,
  StructuredOutput: Braces,
  ListMcpResourcesTool: Unplug,
  ReadMcpResourceTool: Unplug,
  ReadMcpResourceDirTool: Unplug,
  WaitForMcpServers: Unplug,
  McpTaskCheck: ListChecks,
  McpTaskResumePolling: ListChecks,
  McpTaskShowQuestion: ListChecks,
  McpEvents: BellRing,
  PushNotification: Bell,
  MarkChapter: Bookmark,
  WrapUp: Signpost,
  read_app_message: MessageSquareText,
  wait: WaitingIcon,
  DesignSync: Palette,
  Edit: FilePen,
  Delete: Trash2,
  Move: ArrowRightLeft,
  Think: Lightbulb,
  EnterPlanMode: Lightbulb,
  CronCreate: CalendarClock,
  CronDelete: CalendarClock,
  CronList: CalendarClock,
  ScheduleWakeup: AlarmClock,
  RemoteTrigger: RadioTower,
  EnterWorktree: GitBranch,
  ExitWorktree: GitBranch,
  ListAgents: Bot,
  SendMessage: Send,
  Workflow: Workflow,
  ReportFindings: ClipboardCheck,
};

export const toolIcon = (name: string | null, mcp: boolean): IconSource =>
  mcp ? Unplug : ((name && TOOL_ICONS[name]) || Wrench);
