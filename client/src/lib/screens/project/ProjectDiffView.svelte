<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronUp from "@lucide/svelte/icons/chevron-up";
  import { projectFilePath } from "$lib/data/models";
  import { fileNameOf } from "$lib/data/paths";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { copyText } from "$lib/platform/clipboard";
  import FilePreview from "$lib/screens/shared/FilePreview.svelte";
  import LinkToSharedDialog from "$lib/screens/shared/LinkToSharedDialog.svelte";
  import { projectFileUrl } from "$lib/services/projectFilesApi";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { mentionInChat } from "$lib/screens/chat/mention";
  import DiffToggle from "./DiffToggle.svelte";
  import { projectDiffs } from "./projectDiffs.svelte";

  interface Props {
    projectKey: string;
    path: string;
    status: string;
    root: string | null;
    embedded?: boolean;
    onClose: () => void;
  }

  const {
    projectKey,
    path,
    status,
    root,
    embedded = false,
    onClose,
  }: Props = $props();

  let showDiff = $state(settings.projectDiff);
  let anchorAt = $state<number | null>(null);
  let linking = $state(false);

  const fileDiff = $derived(showDiff ? projectDiffs.get(projectKey, path) : null);
  const revision = $derived(projectDiffs.revision(projectKey, path));

  const modified = $derived(status !== "");
  const wholeFile = $derived(status.startsWith("?") || status.includes("D"));
  const absolute = $derived(projectFilePath(root, path));

  const anchors = $derived.by(() => {
    if (!showDiff || !fileDiff || wholeFile) return [];
    const starts = new Set(Object.keys(fileDiff.removed).map(Number));
    let previous = -1;
    for (const line of [...fileDiff.added].sort((first, second) => first - second)) {
      if (line !== previous + 1) starts.add(line);
      previous = line;
    }
    return [...starts].sort((first, second) => first - second);
  });

  const anchor = $derived(anchorAt === null ? null : (anchors[anchorAt] ?? null));

  const ready = $derived(!showDiff || projectDiffs.has(projectKey, path));

  const current = $derived.by(() => {
    if (anchor === null || !fileDiff) return [];
    const lines = new Set(fileDiff.added);
    if (!lines.has(anchor)) return [];
    const block = [anchor];
    let line = anchor;
    while (lines.has(line + 1)) {
      line += 1;
      block.push(line);
    }
    return block;
  });

  const step = (delta: number) => {
    const at = anchorAt === null ? 0 : anchorAt + delta;
    anchorAt = Math.min(Math.max(at, 0), anchors.length - 1);
  };

  $effect(() => {
    void path;
    anchorAt = null;
  });

  $effect(() => {
    void projectDiffs.revision(projectKey, path);
    if (showDiff) void projectDiffs.load(projectKey, path);
  });
</script>

{#snippet diffToggle(lined: boolean)}
  <DiffToggle
    diff={projectDiffs.get(projectKey, path)}
    active={showDiff}
    onToggle={() => {
      showDiff = !showDiff;
      settings.projectDiff = showDiff;
    }}
  >
    {#if lined && anchors.length}
      <TooltipIconButton
        label={t("PREVIOUS_CHANGE")}
        enabled={anchorAt !== null && anchorAt > 0}
        onclick={() => step(-1)}
      >
        <ChevronUp />
      </TooltipIconButton>
      <TooltipIconButton
        label={t("NEXT_CHANGE")}
        enabled={anchorAt === null || anchorAt < anchors.length - 1}
        onclick={() => step(1)}
      >
        <ChevronDown />
      </TooltipIconButton>
    {/if}
  </DiffToggle>
{/snippet}

<FilePreview
  url={projectFileUrl(projectKey, path)}
  filename={fileNameOf(path)}
  databaseFile={{ project: projectKey, path }}
  {embedded}
  extraActions={[
    { id: "mention", run: () => mentionInChat(absolute) },
    { id: "link", run: () => (linking = true) },
  ]}
  onCopyPath={() => void copyText(absolute)}
  actions={modified ? diffToggle : undefined}
  added={showDiff ? (fileDiff?.added ?? []) : []}
  removed={showDiff ? (fileDiff?.removed ?? {}) : {}}
  {current}
  {anchor}
  {ready}
  {revision}
  {onClose}
/>

{#if linking}
  <LinkToSharedDialog source={absolute} project={projectKey} onDismiss={() => (linking = false)} />
{/if}
