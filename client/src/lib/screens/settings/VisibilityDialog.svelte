<script lang="ts" module>
  export const flagText = (value: boolean | null): string => (value === null ? "" : value ? "on" : "off");

  export const flagOf = (text: string): boolean | null => (text === "" ? null : text === "on");
</script>

<script lang="ts">
  import { untrack } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Visibility {
    simple: string;
    steps: string;
    thinking: string;
    toolUse: string;
    fileChange: string;
    hooks: string;
    notices: string;
    compact: string;
    tokens: string;
    timings: string;
  }

  interface Props extends Visibility {
    server?: Visibility | null;
    title?: string;
    onConfirm: (values: Visibility) => void;
    onDismiss: () => void;
  }

  const {
    simple,
    steps,
    thinking,
    toolUse,
    fileChange,
    hooks,
    notices,
    compact,
    tokens,
    timings,
    server = null,
    title = t("VISIBILITY"),
    onConfirm,
    onDismiss,
  }: Props = $props();

  const FULL = { value: "full", label: t("SHOW_FULL") };
  const LABEL = { value: "label", label: t("SHOW_LABEL") };
  const OFF = { value: "off", label: t("SHOW_OFF") };
  const ON = { value: "on", label: t("OPTION_ON") };
  const NO = { value: "off", label: t("OPTION_OFF") };
  const SERVER = { value: "", label: t("SERVER_DEFAULT") };

  const withServer = (base: { value: string; label: string }[]) =>
    server ? [SERVER, ...base] : base;

  const three = withServer([FULL, LABEL, OFF]);
  const two = withServer([FULL, LABEL]);
  const fullOrOff = withServer([FULL, OFF]);
  const onOff = withServer([ON, NO]);
  const stepModes = withServer([
    { value: "on", label: t("STEPS_GROUPED") },
    { value: "off", label: t("STEPS_EACH") },
  ]);

  let values = $state<Visibility>(
    untrack(() => ({ simple, steps, thinking, toolUse, fileChange, hooks, notices, compact, tokens, timings })),
  );

  const isSimple = $derived((values.simple || server?.simple) === "on");

  const named = (options: { value: string; label: string }[], value: string) =>
    options.find((option) => option.value === value)?.label ?? value;

  const inherited = (options: { value: string; label: string }[], value: string, fallback: string) =>
    value === "" && server ? named(options, fallback) : null;
</script>

<CompactDialog {title} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => onConfirm(values)}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    {#if server}
      <SelectField
        label={t("SIMPLE_MODE")}
        selected={values.simple}
        shown={inherited(onOff, values.simple, server.simple)}
        options={onOff}
        onSelect={(value) => (values = { ...values, simple: value })}
      />
    {:else}
      <SwitchRow
        title={t("SIMPLE_MODE")}
        summary={t("SIMPLE_MODE_SUMMARY")}
        checked={isSimple}
        onChange={(checked) => (values = { ...values, simple: checked ? "on" : "off" })}
      />
    {/if}
    <SelectField
      label={t("STEPS")}
      selected={values.steps}
      shown={isSimple ? null : inherited(stepModes, values.steps, server?.steps ?? "")}
      options={stepModes}
      enabled={!isSimple}
      onSelect={(value) => (values = { ...values, steps: value })}
    />
    <SelectField
      label={t("THOUGHT")}
      selected={isSimple ? "off" : values.thinking}
      shown={isSimple ? null : inherited(three, values.thinking, server?.thinking ?? "")}
      options={three}
      enabled={!isSimple}
      onSelect={(value) => (values = { ...values, thinking: value })}
    />
    <SelectField
      label={t("TOOLS")}
      selected={isSimple ? "off" : values.toolUse}
      shown={isSimple ? null : inherited(three, values.toolUse, server?.toolUse ?? "")}
      options={three}
      enabled={!isSimple}
      onSelect={(value) => (values = { ...values, toolUse: value })}
    />
    <SelectField
      label={t("FILE_CHANGES")}
      selected={values.fileChange}
      shown={inherited(three, values.fileChange, server?.fileChange ?? "")}
      options={three}
      onSelect={(value) => (values = { ...values, fileChange: value })}
    />
    <SelectField
      label={t("HOOKS")}
      selected={isSimple ? "off" : values.hooks}
      shown={isSimple ? null : inherited(three, values.hooks, server?.hooks ?? "")}
      options={three}
      enabled={!isSimple}
      onSelect={(value) => (values = { ...values, hooks: value })}
    />
    <SelectField
      label={t("NOTICES")}
      selected={values.notices}
      shown={inherited(fullOrOff, values.notices, server?.notices ?? "")}
      options={fullOrOff}
      onSelect={(value) => (values = { ...values, notices: value })}
    />
    <SelectField
      label={t("COMPACTED")}
      selected={isSimple ? "label" : values.compact}
      shown={isSimple ? null : inherited(two, values.compact, server?.compact ?? "")}
      options={two}
      enabled={!isSimple}
      onSelect={(value) => (values = { ...values, compact: value })}
    />
    {#if server}
      <SelectField
        label={t("SHOW_TOKENS")}
        selected={values.tokens}
        shown={inherited(onOff, values.tokens, server.tokens)}
        options={onOff}
        onSelect={(value) => (values = { ...values, tokens: value })}
      />
    {:else}
      <SwitchRow
        title={t("SHOW_TOKENS")}
        summary={t("SHOW_TOKENS_SUMMARY")}
        checked={values.tokens === "on"}
        onChange={(checked) => (values = { ...values, tokens: checked ? "on" : "off" })}
      />
    {/if}
    {#if server}
      <SelectField
        label={t("SHOW_TOOL_TIME")}
        selected={values.timings}
        shown={inherited(onOff, values.timings, server.timings)}
        options={onOff}
        onSelect={(value) => (values = { ...values, timings: value })}
      />
    {:else}
      <SwitchRow
        title={t("SHOW_TOOL_TIME")}
        summary={t("SHOW_TOOL_TIME_SUMMARY")}
        checked={values.timings === "on"}
        onChange={(checked) => (values = { ...values, timings: checked ? "on" : "off" })}
      />
    {/if}
  </div>
</CompactDialog>
