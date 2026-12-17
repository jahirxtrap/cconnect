<script lang="ts">
  import {
    getLocalTimeZone,
    fromDate,
    Time,
    toCalendarDate,
    toCalendarDateTime,
    today,
    toZoned,
    type DateValue,
  } from "@internationalized/date";
  import ChevronLeft from "@lucide/svelte/icons/chevron-left";
  import ChevronRight from "@lucide/svelte/icons/chevron-right";
  import Clock from "@lucide/svelte/icons/clock";
  import { Calendar, TimeField } from "bits-ui";
  import { untrack } from "svelte";
  import { formatDays, formatDuration, joined, unitName } from "$lib/data/format";
  import { Ticker } from "$lib/data/ticker.svelte";
  import {
    capitalized,
    formatUntil,
    formatZoned,
    MILLIS_PER_SECOND,
    spanIn,
    type TimeUnit,
    UNIT_MILLIS,
    zoneName,
    zoneOffset,
  } from "$lib/data/time";
  import { i18n, t } from "$lib/i18n/index.svelte";
  import { layout } from "$lib/platform/layout.svelte";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog from "$lib/ui/CompactDialog.svelte";
  import { FIELD_LABEL_CLASS, FIELD_RING_CLASS, FIELD_ROW_CLASS, FIELD_WIDE_CLASS } from "$lib/ui/field";
  import InputField from "$lib/ui/InputField.svelte";
  import SegmentedButtons from "$lib/ui/SegmentedButtons.svelte";
  import SelectChip from "$lib/ui/SelectChip.svelte";
  import SelectField from "$lib/ui/SelectField.svelte";

  interface Props {
    name: string;
    expiresAt: number;
    onConfirm: (expiresAt: number) => void;
    onDismiss: () => void;
  }

  const { name, expiresAt, onConfirm, onDismiss }: Props = $props();

  const UNITS: TimeUnit[] = ["second", "minute", "hour", "day"];
  const PRESETS: { amount: number; unit: TimeUnit }[] = [
    { amount: 5, unit: "minute" },
    { amount: 1, unit: "hour" },
    { amount: 1, unit: "day" },
    { amount: 7, unit: "day" },
    { amount: 30, unit: "day" },
  ];
  const ZONE = getLocalTimeZone();

  const clock = new Ticker(MILLIS_PER_SECOND);

  const initial = untrack(() => expiresAt * MILLIS_PER_SECOND);
  const initialZoned = fromDate(new Date(initial), ZONE);
  const initialSpan = spanIn(Math.max(MILLIS_PER_SECOND, initial - Date.now()), UNITS);

  let mode = $state(0);
  let amount = $state(String(initialSpan.amount));
  let unit = $state<TimeUnit>(initialSpan.unit);
  let day = $state<DateValue | undefined>(toCalendarDate(initialZoned));
  let time = $state<Time | undefined>(new Time(initialZoned.hour, initialZoned.minute, initialZoned.second));

  const narrow = $derived(layout.mobile);
  const parsedAmount = $derived(Number(amount));
  const amountValid = $derived(/^\d+$/.test(amount.trim()) && parsedAmount >= 1);
  const target = $derived.by((): number | null => {
    if (mode === 0) return amountValid ? clock.now + parsedAmount * UNIT_MILLIS[unit] : null;
    if (!day || !time) return null;
    return toZoned(toCalendarDateTime(day, time), ZONE).toDate().getTime();
  });
  const future = $derived(target !== null && target > clock.now);
  const unitOptions = $derived(UNITS.map((value) => ({ value, label: unitName(value, amountValid ? parsedAmount : 2) })));
  const zone = $derived(joined(zoneName(target ?? clock.now), zoneOffset(target ?? clock.now)));

  const presetLabel = (preset: { amount: number; unit: TimeUnit }) =>
    preset.unit === "day" ? formatDays(preset.amount) : formatDuration(preset.amount * UNIT_MILLIS[preset.unit]);

  const pick = (preset: { amount: number; unit: TimeUnit }) => {
    amount = String(preset.amount);
    unit = preset.unit;
  };

  const DAY_CLASS =
    "inline-flex size-full cursor-pointer items-center justify-center rounded-full text-body-md tabular-nums transition-colors outline-none select-none hover:bg-hover focus-visible:ring-2 focus-visible:ring-accent-ring data-today:ring-(length:--hairline) data-today:ring-outline data-today:ring-inset data-outside-month:text-faint data-outside-month:opacity-50 data-disabled:cursor-default data-disabled:text-faint data-disabled:hover:bg-transparent data-selected:bg-accent data-selected:text-on-accent data-selected:ring-0 data-selected:hover:bg-accent";
  const NAV_CLASS =
    "inline-flex size-8 cursor-pointer items-center justify-center rounded-full text-on-surface transition-colors hover:bg-hover disabled:cursor-default disabled:opacity-40";
</script>

<CompactDialog title={t("CHANGE_EXPIRY")} subtitle={name} fileSubtitle {onDismiss}>
  {#snippet buttons()}
    <Button onclick={onDismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button enabled={future} onclick={() => target !== null && onConfirm(Math.round(target / MILLIS_PER_SECOND))}>
      {t("SAVE")}
    </Button>
  {/snippet}
  <div class="flex flex-col gap-3.5">
    <SegmentedButtons
      options={[t("EXPIRY_IN"), t("EXPIRY_AT")]}
      selected={mode}
      onSelect={(index) => (mode = index)}
      shortcuts={false}
      fill={narrow}
      class={narrow ? "" : "self-start"}
    />
    {#if mode === 0}
      <div class="flex flex-wrap gap-1.5">
        {#each PRESETS as preset (`${preset.amount}${preset.unit}`)}
          <SelectChip
            label={presetLabel(preset)}
            selected={amountValid && parsedAmount === preset.amount && unit === preset.unit}
            onclick={() => pick(preset)}
          />
        {/each}
      </div>
      <div class={FIELD_ROW_CLASS}>
        <InputField
          label={t("EXPIRY_AMOUNT")}
          value={amount}
          integer
          singleLine
          error={amount.trim() === "" || amountValid ? null : t("EXPIRY_AMOUNT_ERROR")}
          oninput={(value) => (amount = value)}
          class="w-24 shrink-0"
        />
        <SelectField
          label=""
          selected={unit}
          options={unitOptions}
          onSelect={(value) => (unit = value as TimeUnit)}
          class={FIELD_WIDE_CLASS}
        />
      </div>
    {:else}
      <div class="flex gap-3.5 {narrow ? 'flex-col' : 'items-start'}">
        <Calendar.Root
          type="single"
          bind:value={day}
          locale={i18n.resolved}
          weekdayFormat="short"
          minValue={today(ZONE)}
          preventDeselect
          fixedWeeks
          class={narrow ? "self-center" : ""}
        >
          {#snippet children({ months, weekdays })}
            <Calendar.Header class="mb-1 flex items-center justify-between">
              <Calendar.PrevButton class={NAV_CLASS}><ChevronLeft size={18} /></Calendar.PrevButton>
              <Calendar.Heading class="text-label-lg" />
              <Calendar.NextButton class={NAV_CLASS}><ChevronRight size={18} /></Calendar.NextButton>
            </Calendar.Header>
            {#each months as month (month.value.toString())}
              <Calendar.Grid class="border-collapse select-none">
                <Calendar.GridHead>
                  <Calendar.GridRow class="flex">
                    {#each weekdays as weekday (weekday)}
                      <Calendar.HeadCell
                        class="{narrow ? 'w-10' : 'w-9'} h-7 text-center text-caption font-normal text-faint"
                      >
                        {weekday}
                      </Calendar.HeadCell>
                    {/each}
                  </Calendar.GridRow>
                </Calendar.GridHead>
                <Calendar.GridBody>
                  {#each month.weeks as week (week[0].toString())}
                    <Calendar.GridRow class="flex">
                      {#each week as date (date.toString())}
                        <Calendar.Cell {date} month={month.value} class={narrow ? "size-10" : "size-9"}>
                          <Calendar.Day class={DAY_CLASS} />
                        </Calendar.Cell>
                      {/each}
                    </Calendar.GridRow>
                  {/each}
                </Calendar.GridBody>
              </Calendar.Grid>
            {/each}
          {/snippet}
        </Calendar.Root>
        <div class="flex min-w-0 flex-col gap-3.5">
          <div class="flex flex-col">
            <p class={FIELD_LABEL_CLASS}>{t("EXPIRY_TIME")}</p>
            <div class="flex flex-wrap items-center gap-2">
              <TimeField.Root bind:value={time} locale={i18n.resolved} granularity="second">
                <TimeField.Input
                  class="flex w-max cursor-text items-center rounded-md bg-surface-variant px-2.5 py-2 text-body-md tabular-nums {FIELD_RING_CLASS} {future
                    ? 'ring-transparent focus-within:ring-accent'
                    : 'ring-error'}"
                >
                  {#snippet children({ segments })}
                    {#each segments as { part, value }, index (part + index)}
                      {#if part === "literal"}
                        <TimeField.Segment {part} class="text-on-surface-variant">{value}</TimeField.Segment>
                      {:else}
                        <TimeField.Segment {part} class="rounded-xs px-0.5 outline-none focus:bg-accent-soft">
                          {value}
                        </TimeField.Segment>
                      {/if}
                    {/each}
                  {/snippet}
                </TimeField.Input>
              </TimeField.Root>
              <span class="flex min-w-0 items-center gap-1.5 text-body-sm text-on-surface-variant">
                <Clock size={14} class="shrink-0" />
                <span class="truncate">{zone}</span>
              </span>
            </div>
          </div>
          {@render result()}
        </div>
      </div>
    {/if}
    {#if mode === 0}
      {@render result()}
    {/if}
  </div>
</CompactDialog>

{#snippet result()}
  {#if target !== null && future}
    <p class="text-body-sm text-on-surface-variant">
      {t("EXPIRY_RESULT", formatZoned(target))}
      <span class="block text-faint">{capitalized(formatUntil(target, clock.now))}</span>
    </p>
  {:else if target !== null}
    <p class="text-body-sm text-error">{t("EXPIRY_PAST")}</p>
  {/if}
{/snippet}
