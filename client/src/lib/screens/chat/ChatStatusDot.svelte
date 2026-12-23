<script lang="ts" module>
  import { SPINNER_TONES } from "./activityLook";

  const DOTS: Record<string, string> = {
    waiting: "bg-orange",
    failed: "bg-red",
  };

  /** Whether a chat in this state draws a mark of its own. */
  export const marksActivity = (activity: string | null) =>
    activity !== null && (activity in SPINNER_TONES || activity in DOTS);
</script>

<script lang="ts">
  import { isPersistentSession } from "$lib/data/models";
  import StatusDot from "$lib/ui/StatusDot.svelte";

  interface Props {
    activity: string | null;
    resident?: boolean;
    color?: string | null;
  }

  const { activity, resident = false, color = null }: Props = $props();

  const dot = $derived(activity ? DOTS[activity] : undefined);
</script>

<StatusDot
  loading={activity !== null && activity in SPINNER_TONES}
  spinnerClass={activity ? SPINNER_TONES[activity] : undefined}
  class={dot ?? "bg-faint"}
  color={dot ? null : color}
  ring={isPersistentSession(activity, resident)}
/>
