<script lang="ts">
  import RotateCcw from "@lucide/svelte/icons/rotate-ccw";
  import { formatList } from "$lib/data/format";
  import { t } from "$lib/i18n/index.svelte";
  import {
    assignedKeys,
    conflicts,
    describe,
    groupOf,
    isNumbered,
    keysIn,
    shortcuts,
    signature,
    SHORTCUTS,
    type ShortcutDef,
    type ShortcutGroup,
    type ShortcutKeys,
  } from "$lib/platform/shortcuts.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import Pressable from "$lib/ui/Pressable.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    onDismiss: () => void;
  }

  const { onDismiss }: Props = $props();

  const GROUPS: [ShortcutGroup, string][] = [
    ["global", "SCOPE_GENERAL"],
    ["tabs", "TABS"],
    ["chat", "SCOPE_CHAT"],
    ["terminal", "SCOPE_TERMINAL"],
    ["shared", "SCOPE_SHARED"],
    ["browser", "BROWSER"],
    ["project", "PROJECT_FILES"],
    ["databases", "DATABASES"],
  ];

  const MODIFIER_CODES = [
    "ControlLeft",
    "ControlRight",
    "AltLeft",
    "AltRight",
    "ShiftLeft",
    "ShiftRight",
    "MetaLeft",
    "MetaRight",
  ];

  const groups = GROUPS.map(([id, label]) => ({
    id,
    label,
    items: SHORTCUTS.filter((shortcut) => groupOf(shortcut) === id),
  }));

  let draft = $state<ShortcutKeys>({ ...shortcuts.custom });
  let capturing = $state<string | null>(null);
  let clash = $state<ShortcutDef[]>([]);

  const settle = (keys: ShortcutKeys) => {
    draft = keys;
    clash = [];
    capturing = null;
  };

  const capture = (event: KeyboardEvent) => {
    if (!capturing) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (event.key === "Escape") return settle({ ...draft, [capturing]: "" });
    if (MODIFIER_CODES.includes(event.code)) return;
    const keys = assignedKeys(capturing, signature(event));
    if (keys === null) return;
    clash = conflicts(capturing, keys, draft);
    draft = { ...draft, [capturing]: keys };
    capturing = null;
  };

  $effect(() => {
    window.addEventListener("keydown", capture, true);
    return () => window.removeEventListener("keydown", capture, true);
  });

  const start = (id: string) => {
    capturing = capturing === id ? null : id;
    clash = [];
  };

  const clear = (id: string) => {
    const { [id]: _dropped, ...rest } = draft;
    settle(rest);
  };

  const save = () => {
    shortcuts.replace(draft);
    onDismiss();
  };
</script>

<CompactDialog title={t("SHORTCUTS")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={() => settle({})} enabled={Object.keys(draft).length > 0} variant="outlined">{t("RESET")}</Button>
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={save}>{t("SAVE")}</Button>
  {/snippet}

  <div class="flex w-full flex-col">
    <p class="px-2 text-body-sm text-on-surface-variant">{t("SHORTCUTS_HINT")}</p>
    {#each groups as group, index (group.id)}
      <SectionHeader label={t(group.label)} divider={index > 0} />
      {#each group.items as shortcut (shortcut.id)}
        <div class="flex items-center pr-1">
          <Pressable
            onclick={() => start(shortcut.id)}
            class="flex min-w-0 flex-1 items-center gap-3 rounded-item px-2 py-2 text-left"
          >
            <span class="min-w-0 flex-1 truncate text-body-md">{t(shortcut.label)}</span>
            <span
              class="shrink-0 rounded-sm px-2 py-0.5 text-body-sm {capturing === shortcut.id
                ? 'bg-accent text-on-accent'
                : 'text-on-surface-variant'}"
            >
              {capturing === shortcut.id
                ? t(isNumbered(shortcut) ? "SHORTCUTS_PRESS_NUMBER" : "SHORTCUTS_PRESS")
                : describe(keysIn(shortcut.id, draft)) || t("SHORTCUTS_UNASSIGNED")}
            </span>
          </Pressable>
          <TooltipIconButton
            label={t("RESET")}
            enabled={draft[shortcut.id] !== undefined || capturing === shortcut.id}
            onclick={() => clear(shortcut.id)}
          >
            <RotateCcw />
          </TooltipIconButton>
        </div>
      {/each}
    {/each}
    {#if clash.length}
      <ErrorText text={t("SHORTCUTS_CONFLICT", formatList(clash.map((shortcut) => t(shortcut.label))))} class="px-2" />
    {/if}
  </div>
</CompactDialog>
