<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import type { ClaudeApi, PluginOption } from "$lib/services/claudeApi";
  import Button from "$lib/ui/Button.svelte";
  import CenteredProgress from "$lib/ui/CenteredProgress.svelte";
  import CompactDialog, { DIALOG_STATE_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";

  interface Props {
    api: ClaudeApi;
    plugin: string;
    title: string;
    onDismiss: () => void;
  }

  const { api, plugin, title, onDismiss }: Props = $props();

  let fields = $state<PluginOption[] | null>(null);
  let busy = $state(false);
  let error = $state<string | null>(null);
  let values = $state<Record<string, string>>({});

  $effect(() => {
    let live = true;
    void api.pluginOptions(plugin).then((found) => {
      if (!live) return;
      if (found) fields = found;
      else error = t("CONNECTION_ERROR");
    });
    return () => {
      live = false;
    };
  });

  const valueOf = (field: PluginOption) => values[field.key] ?? field.value;

  const blocks = $derived.by(() => {
    const out: PluginOption[][] = [];
    for (const field of fields ?? []) {
      const last = out.at(-1);
      if (field.type === "boolean" && last?.[0].type === "boolean") last.push(field);
      else out.push([field]);
    }
    return out;
  });

  const changed = $derived(
    Object.fromEntries(
      (fields ?? [])
        .filter((field) => valueOf(field) !== field.value && !(field.secret && !valueOf(field)))
        .map((field) => [field.key, valueOf(field).trim()]),
    ),
  );

  const missing = (field: PluginOption) => field.required && !field.configured && !valueOf(field).trim();

  const invalid = (field: PluginOption) => {
    const raw = valueOf(field).trim();
    if (!raw || field.type !== "number") return false;
    const value = Number(raw);
    return Number.isNaN(value) || (field.min !== null && value < field.min) || (field.max !== null && value > field.max);
  };

  const ready = $derived(
    !busy &&
      fields !== null &&
      Object.keys(changed).length > 0 &&
      !fields.some((field) => missing(field) || invalid(field)),
  );

  const save = async () => {
    busy = true;
    error = null;
    const result = await api.setPluginOptions(plugin, changed);
    busy = false;
    if (result.ok) onDismiss();
    else error = result.message || t("CONNECTION_ERROR");
  };
</script>

<CompactDialog {title} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button enabled={ready} onclick={() => void save()}>{t("SAVE")}</Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    {#if error}
      <ErrorText text={error} />
    {/if}
    {#if fields}
      {#each blocks as block (block[0].key)}
        {const field = $derived(block[0])}
        {#if field.type === "boolean"}
          <div>
            {#each block as item (item.key)}
              <SwitchRow
                title={item.title}
                summary={item.description}
                required={item.required}
                checked={valueOf(item) === "true"}
                onChange={(checked) => (values[item.key] = String(checked))}
              />
            {/each}
          </div>
        {:else}
          <div class="flex flex-col gap-1.5">
            {#if field.choices.length}
              <SelectField
                label={field.title}
                selected={valueOf(field)}
                options={field.choices.map((choice) => ({ value: choice, label: choice }))}
                onSelect={(value) => (values[field.key] = value)}
              />
            {:else}
              <InputField
                label={field.title}
                value={valueOf(field)}
                required={field.required}
                secret={field.secret}
                numeric={field.type === "number"}
                placeholder={field.secret && field.configured ? t("PLUGIN_OPTION_KEPT") : (field.default ?? undefined)}
                singleLine
                error={invalid(field) ? t("INVALID_VALUE") : null}
                oninput={(value) => (values[field.key] = value)}
              />
            {/if}
            {#if field.description}
              <p class="text-body-sm text-on-surface-variant">{field.description}</p>
            {/if}
          </div>
        {/if}
      {/each}
    {:else if !error}
      <CenteredProgress class={DIALOG_STATE_CLASS} />
    {/if}
  </div>
</CompactDialog>
