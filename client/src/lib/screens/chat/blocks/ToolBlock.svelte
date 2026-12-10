<script lang="ts">
  import type { Snippet } from "svelte";
  import type { ResultMedia } from "$lib/data/chatModels";
  import { slowDuration } from "$lib/data/format";
  import { previewKindOf } from "$lib/data/previewKind";
  import { gridHeight } from "$lib/ui/gridHeight";
  import { t } from "$lib/i18n/index.svelte";
  import CconnectBlockView from "$lib/ui/CconnectBlockView.svelte";
  import CodeBlock from "$lib/ui/CodeBlock.svelte";
  import MarkdownImage from "$lib/ui/MarkdownImage.svelte";
  import PlainText from "$lib/ui/PlainText.svelte";
  import { MEDIA_ROW_CLASS } from "$lib/ui/mediaFrame";
  import { holderUrl, menuPointOf, sharedHolderOf, type SharedMenuHandler } from "$lib/ui/menuSurface";
  import { toolIcon } from "$lib/ui/toolIcons";
  import Collapsible from "./Collapsible.svelte";
  import { headStatusOf } from "./headTones";

  interface Props {
    name: string | null;
    mcp?: boolean;
    input: string;
    result: string | null;
    running: boolean;
    took?: number | null;
    failed?: boolean;
    blockedBy?: string | null;
    expanded?: boolean | null;
    onToggle?: (() => void) | null;
    resultView?: Snippet<[string]>;
    media?: ResultMedia[] | null;
    onMedia?: ((url: string, filename: string) => void) | null;
    onImageMenu?: SharedMenuHandler | null;
  }

  const {
    name,
    mcp = false,
    input,
    result,
    running,
    took = null,
    failed = false,
    blockedBy = null,
    expanded = null,
    onToggle = null,
    resultView,
    media = null,
    onMedia = null,
    onImageMenu = null,
  }: Props = $props();

  const FIELD_PREFIX = /^([\w-]+):\s*/;
  const PATH_FIELDS = new Set(["file_path", "path", "notebook_path"]);

  const firstLine = $derived(input.split("\n").find((line) => line.trim()) ?? "");
  const headline = $derived(firstLine.replace(FIELD_PREFIX, ""));
  const headlinePath = $derived(PATH_FIELDS.has(firstLine.match(FIELD_PREFIX)?.[1] ?? ""));

  const empty = $derived(!input.trim() && !result?.trim() && !media?.length);
  const readName = $derived(headlinePath ? (headline.split(/[\\/]/).pop() ?? "") : "");

  const urlsOf = (kind: ResultMedia["kind"]) => (media ?? []).filter((item) => item.kind === kind).map((item) => item.url);
  const images = $derived(urlsOf("image"));
  const pdfs = $derived(urlsOf("pdf"));

  const mediaName = (kind: ResultMedia["kind"], index: number) =>
    previewKindOf(readName) === kind ? readName : `${name ?? t("TOOLS")}-${index + 1}.${kind === "pdf" ? "pdf" : "png"}`;

  const mediaMenu = (event: MouseEvent) => {
    const holder = sharedHolderOf(event.target);
    const url = holder && holderUrl(holder);
    const kind = url ? media?.find((item) => item.url === url)?.kind : undefined;
    if (!url || !kind || !onImageMenu) return;
    event.preventDefault();
    onImageMenu(url, mediaName(kind, urlsOf(kind).indexOf(url)), menuPointOf(event));
  };
  const elapsed = $derived(slowDuration(took));
</script>

<Collapsible
  label={name ?? t("TOOLS")}
  icon={toolIcon(name, mcp)}
  preview={headline}
  previewTail={headlinePath}
  stat={running ? null : elapsed}
  status={headStatusOf(failed, blockedBy)}
  labelOnly={empty}
  {running}
  {expanded}
  {onToggle}
>
  {#if input.trim()}
    <p class="font-mono text-body-sm wrap-anywhere whitespace-pre-wrap text-on-surface-variant">{input}</p>
  {/if}
  {#if blockedBy}
    <div class="chat-gap mt-1.5 flex flex-col">
      <PlainText text={t("HOOK_BLOCKED", blockedBy)} class="font-bold text-on-surface-variant" />
      {#if result?.trim()}
        <PlainText text={result.trim()} class="text-on-surface-variant" />
      {/if}
    </div>
  {:else if result?.trim()}
    <div class="mt-1.5">
      {#if resultView}
        {@render resultView(result)}
      {:else}
        <CodeBlock code={result} lang={t("RESULT")} />
      {/if}
    </div>
  {/if}
  {#if !blockedBy && media?.length}
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div class="contents" oncontextmenu={mediaMenu}>
      {#if images.length}
        <div use:gridHeight class="mt-1.5 {MEDIA_ROW_CLASS}">
          {#each images as url, index (url)}
            <MarkdownImage {url} alt={headline} compact onOpen={(src) => onMedia?.(src, mediaName("image", index))} />
          {/each}
        </div>
      {/if}
      {#each pdfs as url, index (url)}
        <div class="mt-1.5">
          <CconnectBlockView
            data={{ type: "pdf", url, title: mediaName("pdf", index) }}
            compact
            onOpen={(src) => onMedia?.(src, mediaName("pdf", index))}
          />
        </div>
      {/each}
    </div>
  {/if}
</Collapsible>
