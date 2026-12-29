<script lang="ts">
  import { untrack } from "svelte";
  import { formatTokens } from "$lib/data/format";
  import { pick } from "$lib/data/pick";
  import { t } from "$lib/i18n/index.svelte";
  import { effortLevelsFor, servedModel, ultracodeFor, type Capabilities } from "$lib/services/capabilitiesApi";
  import type { SettingsPatch, SettingsSnapshot } from "$lib/services/settingsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    capabilities: Capabilities;
    snapshot: SettingsSnapshot;
    onConfirm: (patch: SettingsPatch) => void;
    onDismiss: () => void;
  }

  const { capabilities, snapshot, onConfirm, onDismiss }: Props = $props();

  const INSTRUCTION_LABELS: Record<string, string> = {
    "": t("OPTION_DEFAULT"),
    "claude-md-and-agents-md": t("INSTRUCTION_FILES_BOTH"),
    "claude-md": t("INSTRUCTION_FILES_CLAUDE"),
  };

  const draft = $state(
    untrack(() => ({
      ...pick(
        snapshot,
        "effort",
        "ultracode",
        "subagentEffort",
        "outputStyle",
        "chatLanguage",
        "instructionFiles",
        "streaming",
        "quickReply",
        "todoTools",
        "codeMode",
        "alwaysThinking",
        "blockOutsideWrites",
        "autoCompact",
        "precomputeCompact",
        "autoCompactWindow",
      ),
      model: servedModel(capabilities, snapshot.model),
    })),
  );

  type Draft = typeof draft;
  type Toggle = { [Key in keyof Draft]: Draft[Key] extends boolean ? Key : never }[keyof Draft];

  const compactMin = $derived(snapshot.autoCompactWindowMin);
  const compactMax = $derived(snapshot.autoCompactWindowMax);

  const subagentOptions = $derived(
    [...new Set(["", ...capabilities.subagentEfforts, snapshot.subagentEffort])].map((value) => ({
      value,
      label: value || t("OPTION_DEFAULT"),
    })),
  );

  const windowOptions = $derived.by(() => {
    if (compactMin === null || compactMax === null) return [];
    const current = snapshot.autoCompactWindow;
    const steps = Array.from({ length: Math.floor(compactMax / compactMin) }, (_, index) => compactMin * (index + 1));
    const listed = current === null || steps.includes(current) ? steps : [...steps, current];
    return [
      { value: "", label: t("OPTION_DEFAULT") },
      ...listed.sort((a, b) => a - b).map((value) => ({ value: String(value), label: formatTokens(value) })),
    ];
  });

  const instructionOptions = $derived(
    [...new Set([...Object.keys(INSTRUCTION_LABELS), snapshot.instructionFiles ?? ""])].map((value) => ({
      value,
      label: INSTRUCTION_LABELS[value] ?? value,
    })),
  );

  const styleOptions = $derived(
    [...new Set([...capabilities.outputStyles, snapshot.outputStyle])].map((value) => ({ value, label: value })),
  );

  const levels = $derived(effortLevelsFor(capabilities, draft.model));
  const description = $derived(capabilities.models.find((item) => item.id === draft.model)?.description ?? "");

  const pickModel = (value: string) => {
    draft.model = value;
    if (!effortLevelsFor(capabilities, value).includes(draft.effort)) draft.effort = "default";
  };

  const save = () => {
    const { instructionFiles, autoCompactWindow, ...values } = draft;
    onConfirm({
      ...values,
      chatLanguage: values.chatLanguage.trim(),
      ...(snapshot.instructionFiles !== null && { instructionFiles: instructionFiles || null }),
      ...(compactMin !== null && { autoCompactWindow }),
    });
  };
</script>

{#snippet toggle(key: Toggle, title: string, summary: string)}
  <SwitchRow class="-mt-2" {title} {summary} checked={draft[key]} onChange={(value) => (draft[key] = value)} />
{/snippet}

<CompactDialog title={t("GENERATION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={save}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    <SelectField
      label={t("MODEL")}
      selected={draft.model}
      options={capabilities.models.map((item) => ({ value: item.id, label: item.label }))}
      onSelect={pickModel}
    />
    {#if description}
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{description}</p>
    {/if}
    {#if levels.length}
      <SelectField
        label={t("EFFORT")}
        selected={draft.effort}
        options={levels.map((value) => ({ value, label: value }))}
        onSelect={(value) => (draft.effort = value)}
      />
    {/if}
    {#if ultracodeFor(capabilities, draft.model)}
      {@render toggle("ultracode", t("ULTRACODE"), t("ULTRACODE_DESC"))}
    {/if}
    {#if capabilities.subagentEfforts.length}
      <SelectField
        label={t("SUBAGENT_EFFORT")}
        selected={draft.subagentEffort}
        options={subagentOptions}
        onSelect={(value) => (draft.subagentEffort = value)}
      />
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{t("SUBAGENT_EFFORT_DESC")}</p>
    {/if}
    {#if capabilities.outputStyles.length}
      <SelectField
        label={t("OUTPUT_STYLE")}
        selected={draft.outputStyle}
        options={styleOptions}
        onSelect={(value) => (draft.outputStyle = value)}
      />
    {/if}
    <InputField
      label={t("CHAT_LANGUAGE")}
      value={draft.chatLanguage}
      placeholder={t("CHAT_LANGUAGE_PLACEHOLDER")}
      singleLine
      oninput={(value) => (draft.chatLanguage = value)}
      onClear={() => (draft.chatLanguage = "")}
    />
    {#if snapshot.instructionFiles !== null}
      <SelectField
        label={t("INSTRUCTION_FILES")}
        selected={draft.instructionFiles ?? ""}
        options={instructionOptions}
        onSelect={(value) => (draft.instructionFiles = value)}
      />
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{t("INSTRUCTION_FILES_DESC")}</p>
    {/if}
    {#if capabilities.models.some((item) => item.fastMode)}
      <SwitchRow
        class="-mt-2"
        title={t("FAST_MODE")}
        summary={t("FAST_MODE_DESC")}
        enabled={capabilities.fastMode.disabledReason === null}
        checked={capabilities.fastMode.state === "on"}
        onChange={() => undefined}
      />
    {/if}
    {@render toggle("streaming", t("STREAMING"), t("STREAMING_DESC"))}
    {@render toggle("quickReply", t("QUICK_REPLY"), t("QUICK_REPLY_DESC"))}
    {@render toggle("todoTools", t("TASK_TOOLS"), t("TASK_TOOLS_DESC"))}
    {@render toggle("codeMode", t("CODE_MODE"), t("CODE_MODE_DESC"))}
    {@render toggle("alwaysThinking", t("ALWAYS_THINKING"), t("ALWAYS_THINKING_DESC"))}
    {@render toggle("blockOutsideWrites", t("BLOCK_OUTSIDE_WRITES"), t("BLOCK_OUTSIDE_WRITES_DESC"))}
    {@render toggle("autoCompact", t("AUTO_COMPACT"), t("AUTO_COMPACT_DESC"))}
    {#if draft.autoCompact}
      {@render toggle("precomputeCompact", t("PRECOMPUTE_COMPACT"), t("PRECOMPUTE_COMPACT_DESC"))}
    {/if}
    {#if draft.autoCompact && windowOptions.length}
      <SelectField
        label={t("AUTO_COMPACT_WINDOW")}
        selected={draft.autoCompactWindow === null ? "" : String(draft.autoCompactWindow)}
        options={windowOptions}
        onSelect={(value) => (draft.autoCompactWindow = value === "" ? null : Number(value))}
      />
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{t("AUTO_COMPACT_WINDOW_DESC")}</p>
    {/if}
  </div>
</CompactDialog>
