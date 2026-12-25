<script lang="ts">
  import Trash from "@lucide/svelte/icons/trash";
  import { untrack } from "svelte";
  import { SECONDS_PER_HOUR } from "$lib/data/time";
  import { t } from "$lib/i18n/index.svelte";
  import { sessionsApi, type PeerGrant } from "$lib/services/sessionsApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import InputField from "$lib/ui/InputField.svelte";
  import ListRow from "$lib/ui/ListRow.svelte";
  import SectionHeader from "$lib/ui/SectionHeader.svelte";
  import SwitchRow from "$lib/ui/SwitchRow.svelte";
  import TooltipIconButton from "$lib/ui/TooltipIconButton.svelte";

  interface Props {
    persistent: boolean;
    grace: number;
    limit: number;
    reserve: number;
    onConfirm: (persistent: boolean, grace: number, limit: number, reserve: number) => void;
    onDismiss: () => void;
  }

  const { persistent, grace, limit, reserve, onConfirm, onDismiss }: Props = $props();

  const GRACE_MAX = SECONDS_PER_HOUR;
  const LIMIT_MAX = 20;
  const RESERVE_MAX = 65536;

  let live = $state(untrack(() => persistent));
  let seconds = $state(untrack(() => String(grace)));
  let count = $state(untrack(() => String(limit)));
  let megabytes = $state(untrack(() => String(reserve)));
  let grants = $state.raw<PeerGrant[]>([]);

  void sessionsApi.peerGrants().then((listed) => (grants = listed));

  const withdraw = async (grant: PeerGrant) => {
    if (await sessionsApi.withdrawPeerGrant(grant)) grants = grants.filter((item) => item !== grant);
  };

  const parsedGrace = $derived(Number(seconds));
  const parsedLimit = $derived(Number(count));
  const parsedReserve = $derived(Number(megabytes));
  const graceValid = $derived(/^\d+$/.test(seconds.trim()) && parsedGrace >= 0 && parsedGrace <= GRACE_MAX);
  const limitValid = $derived(/^\d+$/.test(count.trim()) && parsedLimit >= 1 && parsedLimit <= LIMIT_MAX);
  const reserveValid = $derived(/^\d+$/.test(megabytes.trim()) && parsedReserve >= 0 && parsedReserve <= RESERVE_MAX);
</script>

<CompactDialog title={t("SESSIONS")} {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button
      enabled={graceValid && limitValid && reserveValid}
      onclick={() => onConfirm(live, parsedGrace, parsedLimit, parsedReserve)}
    >
      {t("SAVE")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    <SwitchRow
      title={t("PERSISTENT_SESSIONS")}
      summary={t("PERSISTENT_SESSIONS_DESC")}
      checked={live}
      onChange={(checked) => (live = checked)}
    />
    <div class="flex flex-col gap-1.5">
      <InputField
        label={t("SESSION_GRACE")}
        value={seconds}
        integer
        singleLine
        error={seconds.trim() === "" || graceValid ? null : t("SESSION_GRACE_ERROR", GRACE_MAX)}
        oninput={(value) => (seconds = value)}
      />
      <p class="text-body-sm text-on-surface-variant">{t("SESSION_GRACE_HINT")}</p>
    </div>
    <div class="flex flex-col gap-1.5">
      <InputField
        label={t("SESSION_LIMIT")}
        value={count}
        integer
        singleLine
        error={count.trim() === "" || limitValid ? null : t("SESSION_LIMIT_ERROR", LIMIT_MAX)}
        oninput={(value) => (count = value)}
      />
      <p class="text-body-sm text-on-surface-variant">{t("SESSION_LIMIT_HINT")}</p>
    </div>
    <div class="flex flex-col gap-1.5">
      <InputField
        label={t("MEMORY_RESERVE")}
        value={megabytes}
        integer
        singleLine
        error={megabytes.trim() === "" || reserveValid ? null : t("MEMORY_RESERVE_ERROR", RESERVE_MAX)}
        oninput={(value) => (megabytes = value)}
      />
      <p class="text-body-sm text-on-surface-variant">{t("MEMORY_RESERVE_HINT")}</p>
    </div>
    {#if grants.length}
      <div>
        <SectionHeader label={t("PEER_GRANTS")} divider />
        {#each grants as grant (`${grant.sender.id}/${grant.receiver.id}`)}
          <ListRow title={grant.receiver.name} subtitle={t("PEER_GRANT_FROM", grant.sender.name)}>
            {#snippet trailing()}
              <TooltipIconButton label={t("DELETE")} onclick={() => void withdraw(grant)}>
                <Trash />
              </TooltipIconButton>
            {/snippet}
          </ListRow>
        {/each}
      </div>
    {/if}
  </div>
</CompactDialog>
