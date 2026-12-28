<script lang="ts">
  import { invoke } from "@tauri-apps/api/core";
  import { tick } from "svelte";
  import { NOTICE_SHOWN_MS } from "$lib/ui/floatNotice.svelte";
  import { FLOAT_SURFACE_CLASS } from "$lib/ui/menuSurface";
  import { motionOver } from "$lib/ui/motion";

  interface Shown {
    title: string;
    body: string | null;
    left: boolean;
  }

  let card = $state<HTMLElement | null>(null);
  let notice = $state.raw<Shown | null>(null);
  let leaving = $state(false);

  const close = (expand: boolean) => invoke("companion_notice_close", { expand });

  const leave = async () => {
    leaving = true;
    await tick();
    if (card) await motionOver(card);
    await close(false);
  };

  const show = async () => {
    notice = await invoke<Shown | null>("companion_notice_text");
    if (!notice) return;
    await tick();
    await invoke("companion_notice_ready");
    setTimeout(leave, NOTICE_SHOWN_MS);
  };

  void show();
</script>

{#if notice}
  <div class="fixed inset-0 flex items-center p-2.5 {notice.left ? 'justify-end' : 'justify-start'}">
    <button
      bind:this={card}
      type="button"
      onclick={() => void close(true)}
      data-state={leaving ? "closed" : "open"}
      class="menu-surface max-w-full cursor-pointer px-3.5 py-2 text-left text-on-surface {FLOAT_SURFACE_CLASS}"
    >
      <span class="block truncate text-item-title">{notice.title}</span>
      {#if notice.body}
        <span class="line-clamp-2 text-body-md text-on-surface-variant">{notice.body}</span>
      {/if}
    </button>
  </div>
{/if}
