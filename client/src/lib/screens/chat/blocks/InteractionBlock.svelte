<script lang="ts">
  import ChevronDown from "@lucide/svelte/icons/chevron-down";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import Lightbulb from "@lucide/svelte/icons/lightbulb";
  import MessagesSquare from "@lucide/svelte/icons/messages-square";
  import Play from "@lucide/svelte/icons/play";
  import Puzzle from "@lucide/svelte/icons/puzzle";
  import Shield from "@lucide/svelte/icons/shield";
  import { OPTION_LABEL_KEYS, type InteractionData, type InteractionOption } from "$lib/data/chatModels";
  import { t } from "$lib/i18n/index.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CodeBlock from "$lib/ui/CodeBlock.svelte";
  import MarkdownText from "$lib/ui/MarkdownText.svelte";
  import CardPanel from "$lib/ui/CardPanel.svelte";
  import SummaryLine from "$lib/ui/SummaryLine.svelte";

  interface Props {
    data: InteractionData;
    toolName: string | null;
    input: string;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    onAnswer: (requestId: string, optionId: string) => void;
  }

  const { data, toolName, input, expanded = null, onToggle = null, onAnswer }: Props = $props();

  const PEER_REASONS: Record<string, string> = {
    "mode-mismatch": "PEER_HELD_MODE",
  };

  const MOD_BODIES: Record<string, string> = {
    now: "MOD_HOT_RELOAD_NOW",
    turn: "MOD_HOT_RELOAD_TURN",
    more: "MOD_HOT_RELOAD_MORE",
  };

  const optionLabel = (option: InteractionOption) =>
    option.label?.trim() ? option.label : OPTION_LABEL_KEYS[option.id] ? t(OPTION_LABEL_KEYS[option.id]) : option.id;

  const isPlan = $derived(toolName === "ExitPlanMode");
  const isMods = $derived(data.kind === "mods");
  const isPeer = $derived(data.kind === "peer");
  const title = $derived(
    isPlan
      ? t("PLAN")
      : isMods
        ? t("MODS")
        : isPeer
          ? t("SESSION_MESSAGE")
          : (data.title ?? toolName ?? t("PERMISSION_TITLE")),
  );
  const preview = $derived(
    isPlan ? (input.split("\n").find((line) => line.trim())?.replace(/^#+\s*/, "").trim() ?? "") : "",
  );
  const chosen = $derived(data.options.find((option) => option.id === data.resolved));

  let localExpanded = $state(false);

  const isExpanded = $derived(expanded ?? localExpanded);

  const showsPreview = $derived(isPlan && !isExpanded && preview !== "");
  const aside = $derived(showsPreview ? preview : isPeer ? (data.title ?? "") : "");

  const toggle = () => {
    if (onToggle) onToggle();
    else localExpanded = !localExpanded;
  };
</script>

<div class="w-full px-(--page-inset)">
  {#snippet header()}
    {#if isPlan}
      <Lightbulb size={16} class="shrink-0 text-accent" />
    {:else if isMods}
      <Puzzle size={16} class="shrink-0 text-accent" />
    {:else if isPeer}
      <MessagesSquare size={16} class="shrink-0 text-accent" />
    {:else}
      <Shield size={16} class="shrink-0 text-accent" />
    {/if}
    <span
      class="min-w-0 flex-1 truncate text-label-lg select-none {aside
        ? 'text-on-surface-variant'
        : 'text-accent'}"
    >
      <span class={aside ? "text-accent" : ""}>{title}</span>
      {#if aside}&nbsp;&nbsp;{aside}{/if}
    </span>
    {#if isPlan}
      {#if isExpanded}
        <ChevronDown size={18} class="shrink-0 text-on-surface-variant" />
      {:else}
        <ChevronRight size={18} class="shrink-0 text-on-surface-variant" />
      {/if}
    {/if}
  {/snippet}

  <CardPanel dense>
  {#if isPlan}
    <button
      type="button"
      onclick={toggle}
      class="flex w-full cursor-pointer items-center gap-2 rounded-md text-left transition-colors select-none hover:bg-hover"
    >
      {@render header()}
    </button>
  {:else}
    <div class="flex w-full items-center gap-1.5">{@render header()}</div>
  {/if}

  {#if isMods}
    <p class="mt-1 text-body-md">{t("MOD_HOT_RELOAD_QUESTION")}</p>
    <p class="mt-1 text-body-md whitespace-pre-line text-on-surface-variant">
      {t(MOD_BODIES[data.variant ?? ""] ?? MOD_BODIES.turn)}
    </p>
  {:else if isPeer}
    {#if input.trim()}
      <p class="mt-1.5 rounded-md bg-surface-nested px-2.5 py-1.5 text-body-md wrap-anywhere whitespace-pre-line">{input}</p>
    {/if}
    <p class="mt-1 text-body-sm text-on-surface-variant">{t(PEER_REASONS[data.variant ?? ""] ?? "PEER_HELD")}</p>
  {:else if input.trim()}
    {#if isPlan}
      {#if isExpanded}
        <div class="pt-1.5">
          <MarkdownText text={input} />
        </div>
      {/if}
    {:else}
      <div class="mt-1.5">
        <CodeBlock code={input} capped />
      </div>
    {/if}
  {/if}
  {#if data.reason}
    <p class="mt-1 text-body-sm wrap-anywhere whitespace-pre-line text-on-surface-variant">{data.reason}</p>
  {/if}

  {#if data.resolved === null}
    <div class="mt-2 flex flex-wrap gap-2">
      {#each data.options as option (option.id)}
        <Button
          variant="outlined"
          onclick={() => onAnswer(data.requestId, option.id)}
        >
          {optionLabel(option)}
        </Button>
      {/each}
    </div>
  {:else}
    <SummaryLine
      icon={Play}
      fill
      text={optionLabel(chosen ?? { id: data.resolved ?? "", label: null, description: null, preview: null, quick: false })}
      class="mt-1"
    />
  {/if}
  </CardPanel>
</div>
