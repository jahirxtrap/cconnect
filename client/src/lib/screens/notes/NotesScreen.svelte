<script lang="ts">
  import ArrowLeft from "@lucide/svelte/icons/arrow-left";
  import { onDestroy } from "svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import ScreenStack from "$lib/app/ScreenStack.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import AppTopBar from "$lib/ui/AppTopBar.svelte";
  import SearchBar, { HEADER_SEARCH_CLASS } from "$lib/ui/SearchBar.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import NotesActions from "./NotesActions.svelte";
  import NotesEditor from "./NotesEditor.svelte";
  import NotesList from "./NotesList.svelte";
  import { noteLabel, notes, type Note } from "./notes.svelte";

  const SPLIT_WIDTH = 840;

  let openId = $state<string | null>(null);
  let width = $state(0);

  const split = $derived(!layout.mobile && width >= SPLIT_WIDTH);
  const open = $derived(openId === null ? null : notes.find(openId));
  const editing = $derived(split ? null : open);
  const shown = $derived(open ?? (split ? (notes.listed[0] ?? null) : null));

  const select = (id: string | null) => {
    if (openId && openId !== id) notes.discardEmpty(openId);
    openId = id;
  };

  const close = () => select(null);

  const create = () => select(notes.create());

  const searchFor = (value: string) => {
    notes.query = value;
    notes.searching = value.length > 0;
  };

  navigation.intercept(() => (editing ? close : null), { screen: true });

  onDestroy(() => {
    if (openId) notes.discardEmpty(openId);
  });
</script>

{#snippet headerSearch()}
  <SearchBar value={notes.query} oninput={searchFor} placeholder={t("SEARCH_NOTES")} class={HEADER_SEARCH_CLASS} />
{/snippet}

{#snippet head(title: string, note: Note | null, back: () => void)}
  <AppTopBar {title} search={split ? headerSearch : undefined}>
    {#snippet navigationIcon()}
      <TooltipIconButton label={t("BACK")} onclick={back}>
        <ArrowLeft />
      </TooltipIconButton>
    {/snippet}
    {#snippet actions()}
      <NotesActions {note} wide={split} onNew={create} onClosed={close} />
    {/snippet}
  </AppTopBar>
{/snippet}

<div bind:clientWidth={width} class="h-full">
<ScreenStack open={editing !== null}>
  {@render head(t("NOTES"), null, () => navigation.back())}

  {#if split && (notes.listed.length || notes.searching)}
    <div
      class="grid min-h-0 flex-1 grid-cols-[300px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] px-(--page-inset) pb-(--page-inset)"
    >
      <NotesList column selectedId={shown?.id ?? null} onOpen={select} />
      <div class="flex min-h-0 flex-col pl-(--page-inset)">
        {#if shown}
          {#key shown.id}
            <NotesEditor note={shown} inset={false}>
              {#snippet actions()}
                <NotesActions note={shown} wide onNew={create} onClosed={close} />
              {/snippet}
            </NotesEditor>
          {/key}
        {:else}
          <div class="min-h-0 flex-1 rounded-panel bg-card"></div>
        {/if}
      </div>
    </div>
  {:else}
    <NotesList onOpen={select} />
  {/if}

  {#snippet over()}
    {#if editing}
      {@render head(noteLabel(editing), editing, close)}
      <NotesEditor note={editing} />
    {/if}
  {/snippet}
</ScreenStack>
</div>
