<script lang="ts">
  import { untrack } from "svelte";
  import { formatTokens } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import { effortLevelsFor, ultracodeFor, type Capabilities } from "$lib/services/capabilitiesApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    capabilities: Capabilities;
    model: string;
    effort: string;
    ultracode: boolean;
    outputStyle: string;
    streaming: boolean;
    quickReply: boolean;
    todoTools: boolean;
    codeMode: boolean;
    chatLanguage: string;
    alwaysThinking: boolean;
    autoCompact: boolean;
    autoCompactWindow: number | null;
    compactMin: number | null;
    compactMax: number | null;
    precomputeCompact: boolean;
    instructionFiles: string | null;
    subagentEffort: string;
    blockOutsideWrites: boolean;
    onConfirm: (values: {
      model: string;
      effort: string;
      ultracode: boolean;
      outputStyle: string;
      streaming: boolean;
      quickReply: boolean;
      todoTools: boolean;
      codeMode: boolean;
      chatLanguage: string;
      alwaysThinking: boolean;
      autoCompact: boolean;
      autoCompactWindow: number | null;
      precomputeCompact: boolean;
      instructionFiles: string | null;
      subagentEffort: string;
      blockOutsideWrites: boolean;
    }) => void;
    onDismiss: () => void;
  }

  const {
    capabilities,
    model,
    effort,
    ultracode,
    outputStyle,
    streaming,
    quickReply,
    todoTools,
    codeMode,
    chatLanguage,
    alwaysThinking,
    autoCompact,
    autoCompactWindow,
    compactMin,
    compactMax,
    precomputeCompact,
    instructionFiles,
    subagentEffort,
    blockOutsideWrites,
    onConfirm,
    onDismiss,
  }: Props = $props();

  const INSTRUCTION_LABELS: Record<string, string> = {
    "": t("OPTION_DEFAULT"),
    "claude-md-and-agents-md": t("INSTRUCTION_FILES_BOTH"),
    "claude-md": t("INSTRUCTION_FILES_CLAUDE"),
  };

  let selectedModel = $state(untrack(() => model));
  let selectedEffort = $state(untrack(() => effort));
  let orchestrate = $state(untrack(() => ultracode));
  let selectedStyle = $state(untrack(() => outputStyle));
  let streamTokens = $state(untrack(() => streaming));
  let answerAtOnce = $state(untrack(() => quickReply));
  let taskTools = $state(untrack(() => todoTools));
  let scriptTools = $state(untrack(() => codeMode));
  let language = $state(untrack(() => chatLanguage));
  let thinkAlways = $state(untrack(() => alwaysThinking));
  let compactAuto = $state(untrack(() => autoCompact));
  let compactAt = $state(untrack(() => (autoCompactWindow === null ? "" : String(autoCompactWindow))));
  let compactAhead = $state(untrack(() => precomputeCompact));
  let instructions = $state(untrack(() => instructionFiles ?? ""));
  let subagentLevel = $state(untrack(() => subagentEffort));
  let writesInside = $state(untrack(() => blockOutsideWrites));

  const subagentOptions = $derived(
    [...new Set(["", ...capabilities.subagentEfforts, subagentEffort])].map((value) => ({
      value,
      label: value || t("OPTION_DEFAULT"),
    })),
  );

  const windowOptions = $derived.by(() => {
    if (compactMin === null || compactMax === null) return [];
    const steps = Array.from({ length: Math.floor(compactMax / compactMin) }, (_, index) => compactMin * (index + 1));
    const listed = autoCompactWindow === null || steps.includes(autoCompactWindow) ? steps : [...steps, autoCompactWindow];
    return [
      { value: "", label: t("OPTION_DEFAULT") },
      ...listed.sort((a, b) => a - b).map((value) => ({ value: String(value), label: formatTokens(value) })),
    ];
  });

  const instructionOptions = $derived(
    [...new Set([...Object.keys(INSTRUCTION_LABELS), instructionFiles ?? ""])].map((value) => ({
      value,
      label: INSTRUCTION_LABELS[value] ?? value,
    })),
  );

  const styleOptions = $derived([...new Set([...capabilities.outputStyles, outputStyle])].map((value) => ({ value, label: value })));

  const levels = $derived(effortLevelsFor(capabilities, selectedModel));
  const description = $derived(capabilities.models.find((item) => item.id === selectedModel)?.description ?? "");

  const pickModel = (value: string) => {
    selectedModel = value;
    if (!effortLevelsFor(capabilities, value).includes(selectedEffort)) selectedEffort = "default";
  };
</script>

<CompactDialog title={t("GENERATION")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button
      onclick={() =>
        onConfirm({
          model: selectedModel,
          effort: selectedEffort,
          ultracode: orchestrate,
          outputStyle: selectedStyle,
          streaming: streamTokens,
          quickReply: answerAtOnce,
          todoTools: taskTools,
          codeMode: scriptTools,
          chatLanguage: language.trim(),
          alwaysThinking: thinkAlways,
          autoCompact: compactAuto,
          autoCompactWindow: compactAt === "" ? null : Number(compactAt),
          precomputeCompact: compactAhead,
          instructionFiles: instructions || null,
          subagentEffort: subagentLevel,
          blockOutsideWrites: writesInside,
        })}
    >
      {t("SAVE")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    <SelectField
      label={t("MODEL")}
      selected={selectedModel}
      options={capabilities.models.map((item) => ({ value: item.id, label: item.label }))}
      onSelect={pickModel}
    />
    {#if description}
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{description}</p>
    {/if}
    {#if levels.length}
      <SelectField
        label={t("EFFORT")}
        selected={selectedEffort}
        options={levels.map((value) => ({ value, label: value }))}
        onSelect={(value) => (selectedEffort = value)}
      />
    {/if}
    {#if ultracodeFor(capabilities, selectedModel)}
      <SwitchRow
        class="-mt-2"
        title={t("ULTRACODE")}
        summary={t("ULTRACODE_DESC")}
        checked={orchestrate}
        onChange={(value) => (orchestrate = value)}
      />
    {/if}
    {#if capabilities.subagentEfforts.length}
      <SelectField
        label={t("SUBAGENT_EFFORT")}
        selected={subagentLevel}
        options={subagentOptions}
        onSelect={(value) => (subagentLevel = value)}
      />
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{t("SUBAGENT_EFFORT_DESC")}</p>
    {/if}
    {#if capabilities.outputStyles.length}
      <SelectField
        label={t("OUTPUT_STYLE")}
        selected={selectedStyle}
        options={styleOptions}
        onSelect={(value) => (selectedStyle = value)}
      />
    {/if}
    <InputField
      label={t("CHAT_LANGUAGE")}
      value={language}
      placeholder={t("CHAT_LANGUAGE_PLACEHOLDER")}
      singleLine
      oninput={(value) => (language = value)}
      onClear={() => (language = "")}
    />
    {#if instructionFiles !== null}
      <SelectField
        label={t("INSTRUCTION_FILES")}
        selected={instructions}
        options={instructionOptions}
        onSelect={(value) => (instructions = value)}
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
    <SwitchRow
      class="-mt-2"
      title={t("STREAMING")}
      summary={t("STREAMING_DESC")}
      checked={streamTokens}
      onChange={(value) => (streamTokens = value)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("QUICK_REPLY")}
      summary={t("QUICK_REPLY_DESC")}
      checked={answerAtOnce}
      onChange={(value) => (answerAtOnce = value)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("TASK_TOOLS")}
      summary={t("TASK_TOOLS_DESC")}
      checked={taskTools}
      onChange={(value) => (taskTools = value)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("CODE_MODE")}
      summary={t("CODE_MODE_DESC")}
      checked={scriptTools}
      onChange={(value) => (scriptTools = value)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("ALWAYS_THINKING")}
      summary={t("ALWAYS_THINKING_DESC")}
      checked={thinkAlways}
      onChange={(value) => (thinkAlways = value)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("BLOCK_OUTSIDE_WRITES")}
      summary={t("BLOCK_OUTSIDE_WRITES_DESC")}
      checked={writesInside}
      onChange={(value) => (writesInside = value)}
    />
    <SwitchRow
      class="-mt-2"
      title={t("AUTO_COMPACT")}
      summary={t("AUTO_COMPACT_DESC")}
      checked={compactAuto}
      onChange={(value) => (compactAuto = value)}
    />
    {#if compactAuto}
      <SwitchRow
        class="-mt-2"
        title={t("PRECOMPUTE_COMPACT")}
        summary={t("PRECOMPUTE_COMPACT_DESC")}
        checked={compactAhead}
        onChange={(value) => (compactAhead = value)}
      />
    {/if}
    {#if compactAuto && windowOptions.length}
      <SelectField
        label={t("AUTO_COMPACT_WINDOW")}
        selected={compactAt}
        options={windowOptions}
        onSelect={(value) => (compactAt = value)}
      />
      <p class="-mt-2.5 text-body-sm text-on-surface-variant">{t("AUTO_COMPACT_WINDOW_DESC")}</p>
    {/if}
  </div>
</CompactDialog>
