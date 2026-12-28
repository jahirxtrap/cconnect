<script lang="ts">
  import { openFilePreview } from "$lib/app/filePreview";
  import type { Finding } from "$lib/data/findings";
  import { joined } from "$lib/data/format";
  import { fileNameOf } from "$lib/data/paths";
  import { plural, t } from "$lib/i18n/index.svelte";
  import { servedFileName } from "$lib/services/fileLinks";
  import { contextFileLinks, contextFindingChanges } from "$lib/services/serverContext";
  import Chip from "$lib/ui/Chip.svelte";
  import { fileIcon } from "$lib/ui/fileIcons";
  import PlainText from "$lib/ui/PlainText.svelte";
  import { toolIcon } from "$lib/ui/toolIcons";
  import type { Running } from "../activityLook";
  import Collapsible from "./Collapsible.svelte";
  import type { HeadStatus } from "./headTones";

  interface Props {
    name: string;
    call: string | null;
    findings: Finding[];
    running: Running;
    status?: HeadStatus | null;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
  }

  const { name, call, findings, running, status = null, expanded = null, onToggle = null }: Props = $props();

  const IMPORTANT = "important";
  const LABELS: Record<string, string> = {
    [IMPORTANT]: "FINDING_IMPORTANT",
    pre_existing: "FINDING_PRE_EXISTING",
    nit: "FINDING_NIT",
    CONFIRMED: "FINDING_CONFIRMED",
    PLAUSIBLE: "FINDING_PLAUSIBLE",
    fixed: "FINDING_FIXED",
    skipped: "FINDING_SKIPPED",
    no_change_needed: "FINDING_NO_CHANGE",
  };

  const fileLink = contextFileLinks();
  const changeOf = contextFindingChanges();

  const open = (url: string, line: number | null, index: number) =>
    openFilePreview({ url, name: servedFileName(url), onDelete: null, line, change: call ? changeOf(call, index) : null });

  const labelOf = (value: string | null) => value && (LABELS[value] ? t(LABELS[value]) : value);
  const placeOf = (finding: Finding, file: string) => (finding.line === null ? fileNameOf(file) : `${fileNameOf(file)}:${finding.line}`);
  const count = $derived(findings.length ? plural("FINDINGS_COUNT", findings.length) : t("FINDINGS_NONE"));
</script>

<Collapsible
  label={name}
  icon={toolIcon(name, false)}
  preview={findings[0]?.summary ?? count}
  stat={findings.length ? count : null}
  {status}
  labelOnly={!findings.length}
  {running}
  {expanded}
  {onToggle}
>
  <ul class="flex flex-col gap-3">
    {#each findings as finding, index (index)}
      {const url = $derived(finding.file && fileLink(finding.file))}
      <li class="chat-gap flex flex-col">
        <PlainText text={finding.summary} />
        <div class="flex flex-wrap items-center gap-x-2 gap-y-1.5 text-body-sm">
          {#if finding.file}
            <Chip name={placeOf(finding, finding.file)} icon={fileIcon(finding.file)} onclick={url ? () => open(url, finding.line, index) : undefined} />
          {/if}
          {#if finding.severity === IMPORTANT}
            <span class="text-orange">{labelOf(finding.severity)}</span>
          {/if}
          <span class="text-on-surface-variant">
            {joined(finding.severity !== IMPORTANT && labelOf(finding.severity), labelOf(finding.verdict), labelOf(finding.outcome))}
          </span>
        </div>
        {#if finding.scenario}
          <PlainText text={finding.scenario} class="text-on-surface-variant" />
        {/if}
      </li>
    {/each}
  </ul>
</Collapsible>
