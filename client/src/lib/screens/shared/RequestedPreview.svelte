<script lang="ts">
  import type { PreviewRequest } from "$lib/app/navigation.svelte";
  import DiffToggle from "$lib/screens/project/DiffToggle.svelte";
  import type { FileChange } from "$lib/services/sessionsApi";
  import FilePreview from "./FilePreview.svelte";

  interface Props {
    request: PreviewRequest;
    embedded?: boolean;
    onChange: (request: PreviewRequest) => void;
    onClose: () => void;
  }

  const { request, embedded = false, onChange, onClose }: Props = $props();

  let found = $state.raw<{ asked: Promise<FileChange | null>; change: FileChange | null } | null>(null);
  let shown = $state(true);

  const asked = $derived(request.change ?? null);
  const ready = $derived(asked === null || found?.asked === asked);
  const change = $derived(ready && asked ? (found?.change ?? null) : null);
  const line = $derived(request.line ?? null);

  const pick = (index: number) => {
    const { gallery } = request;
    const item = gallery?.[index];
    if (item) onChange({ ...item, gallery });
  };

  $effect(() => {
    const wanted = asked;
    if (!wanted) return;
    shown = true;
    void wanted.then((answer) => {
      if (wanted === asked) found = { asked: wanted, change: answer };
    });
  });
</script>

{#snippet diffToggle()}
  <DiffToggle diff={change} active={shown} onToggle={() => (shown = !shown)} />
{/snippet}

<FilePreview
  {embedded}
  url={request.url}
  filename={request.name}
  forcedKind={request.kind}
  onDelete={request.onDelete}
  links={request.links}
  gallery={request.gallery}
  drawing={request.drawing}
  file={request.file}
  missing={request.missing}
  facts={request.facts}
  actions={change ? diffToggle : undefined}
  change={shown ? change : null}
  current={line === null ? [] : [line]}
  anchor={line}
  {ready}
  onPick={pick}
  {onClose}
/>
