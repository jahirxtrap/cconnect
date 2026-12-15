<script lang="ts">
  import { viewFor } from "$lib/app/screens";
  import { settings } from "$lib/data/settings.svelte";
  import { t } from "$lib/i18n/index.svelte";
  import { can } from "$lib/platform/appWindow";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";
  import { windowBackdrop } from "./backdrop.svelte";
  import { panes } from "./panes.svelte";

  const chat = viewFor("chat");
</script>

<nav
  class="flex h-full min-h-0 shrink-0 flex-col items-center gap-0.5 overflow-x-hidden overflow-y-auto p-1 scrollbar-thin {windowBackdrop.barClass} {settings.companionBarSide ===
  'left'
    ? 'order-first'
    : ''}"
>
  <TooltipIconButton label={t(chat.label)} selected={panes.chatCentered} onclick={() => panes.setView("center", "chat")}>
    <chat.icon />
  </TooltipIconButton>
  {#each can.views ?? [] as kind (kind)}
    {@const view = viewFor(kind)}
    <TooltipIconButton
      label={t(view.label)}
      selected={panes.centerKind === kind}
      onclick={() => panes.setView("center", kind)}
    >
      <view.icon />
    </TooltipIconButton>
  {/each}
</nav>
