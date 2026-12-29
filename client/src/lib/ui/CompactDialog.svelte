<script module lang="ts">
  export const DIALOG_PAGE_CLASS = "scrollbar-thin overflow-x-hidden overflow-y-auto px-5";

  export const DIALOG_LIST_CLASS = "scrollbar-thin flex max-h-[420px] flex-col overflow-x-hidden overflow-y-auto";

  export const DIALOG_STATE_CLASS = "mt-1 h-18";

  export const DIALOG_HEADED_STATE_CLASS = "mt-3.5 h-18";

  export const DIALOG_SECTIONS_CLASS = "flex min-h-full w-full flex-col [--page-inset:0px]";

  export const DIALOG_FORM_CLASS = "flex w-full flex-col gap-2";
</script>

<script lang="ts">
  import { Dialog } from "bits-ui";
  import { untrack, type Snippet } from "svelte";
  import { coverScreen, keepOnTitleBar } from "$lib/app/titleBarCover.svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import CenteredProgress from "./CenteredProgress.svelte";
  import { DIALOG_OVERLAY_CLASS, DIALOG_SURFACE_CLASS } from "./menuSurface";
  import { middleEllipsis } from "./ellipsis";
  import { focusFromKeyboard } from "./keyboardFocus";

  interface Props {
    title: string;
    onDismiss: () => void;
    subtitle?: string | null;
    fileTitle?: boolean;
    fileSubtitle?: boolean;
    description?: string | null;
    titleLeading?: Snippet;
    titleTrailing?: Snippet;
    header?: Snippet;
    buttons?: Snippet;
    paged?: boolean;
    fullHeight?: boolean;
    loading?: boolean;
    children?: Snippet;
  }

  const {
    title,
    onDismiss,
    subtitle,
    fileTitle = false,
    fileSubtitle = false,
    description,
    titleLeading,
    titleTrailing,
    header,
    buttons,
    paged = false,
    fullHeight = false,
    loading = false,
    children,
  }: Props = $props();

  const above = untrack(() => navigation.viewing !== null);
  const beneath = $derived(!above && navigation.viewing !== null);
  let returned = $state(false);

  $effect(() => {
    if (!beneath) return coverScreen(() => onDismiss());
    returned = true;
  });
</script>

<Dialog.Root open={!beneath} onOpenChange={(open) => !open && onDismiss()}>
  <Dialog.Portal>
    <Dialog.Overlay class={DIALOG_OVERLAY_CLASS} data-instant={returned || undefined} />
    <Dialog.Content
      forceMount
      data-instant={returned || undefined}
      preventBodyPointerEvents={false}
      onOpenAutoFocus={focusFromKeyboard}
      onInteractOutside={keepOnTitleBar}
      class="{DIALOG_SURFACE_CLASS} {beneath ? 'invisible' : ''} safe-inset fixed z-60 m-auto flex {fullHeight
        ? 'h-(--dialog-max-height)'
        : 'centered-height h-max max-h-(--dialog-max-height)'} w-[min(42rem,calc(100vw-2rem))] flex-col p-5"
    >
      <div class="flex items-center {titleLeading ? 'gap-3' : ''}">
        {@render titleLeading?.()}
        <div class="min-w-0 flex-1">
          <Dialog.Title class="truncate text-dialog-title">
            {#if fileTitle}
              <span {@attach middleEllipsis(title)} class="block overflow-hidden whitespace-nowrap"></span>
            {:else}
              {title}
            {/if}
          </Dialog.Title>
          {#if subtitle && fileSubtitle}
            <p {@attach middleEllipsis(subtitle)} class="truncate text-topbar-subtitle text-on-surface-variant"></p>
          {:else if subtitle}
            <p class="truncate text-topbar-subtitle text-on-surface-variant">{subtitle}</p>
          {/if}
          {#if description}
            <Dialog.Description class="mt-1 text-body-md wrap-anywhere whitespace-pre-line text-on-surface-variant">
              {description}
            </Dialog.Description>
          {/if}
        </div>
        {@render titleTrailing?.()}
      </div>
      {#if header}
        <div class="mt-1.5 shrink-0">{@render header()}</div>
      {/if}
      {#if children}
        <div
          class="-mx-5 min-h-0 {fullHeight ? 'flex-1' : 'shrink'} {paged
            ? 'flex flex-col'
            : `overflow-x-clip ${DIALOG_PAGE_CLASS}`} {header ? 'mt-0.5' : 'mt-3'}"
        >
          {#if loading}
            <CenteredProgress class="h-full" />
          {:else}
            {@render children()}
          {/if}
        </div>
      {/if}
      {#if buttons}
        <div class="{children ? 'mt-4' : 'mt-5'} flex flex-wrap justify-end gap-2">{@render buttons()}</div>
      {/if}
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
