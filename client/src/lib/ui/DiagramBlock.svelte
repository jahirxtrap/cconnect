<script lang="ts">
  import { untrack } from "svelte";
  import { openFilePreview } from "$lib/app/filePreview";
  import { theme } from "$lib/design/theme.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { drawDiagram, drawnBefore } from "$lib/markdown/diagrams";
  import { contextServer, contextSharedFolder } from "$lib/services/serverContext";
  import CodeBlock from "./CodeBlock.svelte";
  import DrawingView from "./DrawingView.svelte";

  interface Props {
    source: string;
    lang: string;
  }

  const { source, lang }: Props = $props();

  const server = contextServer();
  const folder = contextSharedFolder();

  let svg = $state<string | null>(untrack(() => drawnBefore(source, theme.dark)));

  $effect(() => {
    let active = true;
    drawDiagram(source, theme.dark).then(
      (drawn) => active && (svg = drawn),
      () => active && (svg = null),
    );
    return () => {
      active = false;
    };
  });

  const open = () =>
    openFilePreview({
      url: "",
      name: t("DIAGRAM"),
      kind: "drawing",
      drawing: { svg: () => svg ?? "", server: server(), folder: folder() },
      onDelete: null,
    });
</script>

<div class="w-full">
  <CodeBlock code={source} {lang} drawn={svg === null ? null : diagram} />
</div>

{#snippet diagram()}
  <button type="button" onclick={open} aria-label={t("DIAGRAM")} class="flex w-full cursor-pointer justify-center px-2.5 pb-2.5">
    <DrawingView svg={svg ?? ""} class="flex w-full justify-center [&>svg]:h-auto [&>svg]:max-h-[70vh] [&>svg]:max-w-full" />
  </button>
{/snippet}
