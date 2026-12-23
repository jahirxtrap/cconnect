<script lang="ts">
  import type { ChatMessage } from "$lib/data/chatModels";
  import { slowDuration } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import type { SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import type { Running } from "../activityLook";
  import { wholeKey } from "../blockExpansion.svelte";
  import { callSummary, currentStep, rowRunning, standsAlone } from "../toolRuns";
  import Collapsible from "./Collapsible.svelte";
  import { headStatusOf, type HeadStatus } from "./headTones";
  import { liveCalls } from "./liveCalls";
  import NestedRows from "./NestedRows.svelte";
  import { rowExpansion } from "./rowExpansion";
  import { timingsShown } from "./timings";

  interface Props {
    message: ChatMessage;
    running: Running;
    active?: boolean | null;
    nested?: boolean;
    described?: boolean;
    status?: HeadStatus | null;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onSharedLink?: (url: string, filename: string) => void;
    onSharedMenu?: SharedMenuHandler | null;
  }

  const {
    message,
    running,
    active = null,
    nested = false,
    described = false,
    status = null,
    expanded = null,
    onToggle = null,
    onSharedLink,
    onSharedMenu = null,
  }: Props = $props();

  const timings = timingsShown();
  const step = $derived(nested && !message.children.length && !!message.text);
  const calls = liveCalls();
  const working = $derived(active ?? running === true);
  const runningRow = $derived(rowRunning(calls().calls, calls().backgroundIds, working));
  const live = $derived(
    running === true ? message.children : message.children.filter((row, index) => runningRow(row, index === message.children.length - 1)),
  );
  const rows = $derived(
    !nested && !described && message.text && message.children.length ? [{ ...message, children: [] }, ...message.children] : message.children,
  );
  const beside = $derived(rows.filter(standsAlone));

  const opened = rowExpansion();
  const mixed = $derived(beside.length > 0 && beside.length < rows.length);
  const detailed = $derived(mixed && !!opened?.isOpen(wholeKey(message)));
  const whole = $derived(detailed || (!!expanded && !beside.length));

  const toggleDetail = () => opened?.toggle(wholeKey(message));

  const toggle = () => {
    const [wasDetailed, wasExpanded] = [detailed, expanded];
    if (wasDetailed) toggleDetail();
    if (wasExpanded || !wasDetailed) onToggle?.();
  };
</script>

{#snippet attached()}
  <NestedRows rows={beside} active={working} attached {onSharedLink} {onSharedMenu} />
{/snippet}

<Collapsible
  label={step ? message.text : (message.toolName ?? t("TOOLS"))}
  icon={toolIcon(message.toolName, false)}
  preview={step ? "" : (running && !whole && (message.text || currentStep(live))) || callSummary(message.children, timings())}
  previewOpen
  stat={running ? null : slowDuration(message.durationMs)}
  labelOnly={!rows.length}
  tone={step ? "quiet" : "process"}
  status={status ?? headStatusOf(message.toolFailed)}
  {running}
  expanded={whole}
  onToggle={toggle}
  onWhole={mixed && opened ? toggleDetail : null}
  attached={expanded && !whole ? attached : undefined}
>
  <NestedRows {rows} active={working} {onSharedLink} {onSharedMenu} />
</Collapsible>
