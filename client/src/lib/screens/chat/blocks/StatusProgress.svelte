<script lang="ts">
  import Archive from "@lucide/svelte/icons/archive";
  import Clock3 from "@lucide/svelte/icons/clock-3";
  import { retryReason, type ApiRetry } from "$lib/data/apiRetry";
  import { formatDuration, joined } from "$lib/data/format";
  import { Countdown } from "$lib/data/ticker.svelte";
  import { MILLIS_PER_SECOND } from "$lib/data/time";
  import { resetsText } from "$lib/data/usageWindows";
  import { t } from "$lib/i18n/index.svelte";
  import LinearProgress from "$lib/ui/LinearProgress.svelte";
  import NoticeCard from "./NoticeCard.svelte";
  import type { Tint } from "./tint";

  interface Props {
    kind: "retrying" | "compacting";
    retry?: ApiRetry | null;
  }

  const { kind, retry = null }: Props = $props();

  const clock = new Countdown(
    () => retry?.until ?? null,
    () => MILLIS_PER_SECOND,
  );

  const compacting = $derived(kind === "compacting");
  const tone = $derived<Tint>(compacting ? "blue" : "orange");
  const label = $derived(compacting ? t("COMPACTING") : t("STATUS_RETRYING"));
  const left = $derived(retry ? clock.left(retry.until) : 0);
  const reason = $derived(retry ? retryReason(retry) : null);
  const detail = $derived(
    retry
      ? joined(
          t("STATUS_RETRY_ATTEMPT", retry.attempt, retry.maxRetries),
          left > 0 && t("STATUS_RETRY_NEXT", formatDuration(Math.ceil(left / MILLIS_PER_SECOND) * MILLIS_PER_SECOND)),
          reason && t(reason),
          resetsText(retry.resetsAt, clock.now),
        )
      : "",
  );
  const countdown = $derived(retry && left > 0 && retry.delayMs > 0 ? left / retry.delayMs : null);
</script>

<NoticeCard {tone} icon={compacting ? Archive : Clock3} title={label} {detail}>
  <LinearProgress value={countdown} {tone} class="mt-2" />
</NoticeCard>
