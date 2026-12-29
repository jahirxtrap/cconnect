<script lang="ts">
  import { t } from "$lib/i18n/index.svelte";
  import { FIELD_PORT_CLASS, FIELD_ROW_CLASS, FIELD_WIDE_CLASS } from "./field";
  import InputField from "./InputField.svelte";

  interface Props {
    host: string;
    port: string;
    onHost: (value: string) => void;
    onPort: (value: string) => void;
    hostLabel?: string;
    portLabel?: string;
    portPlaceholder?: string;
    hostOptional?: boolean;
    portOptional?: boolean;
    withPort?: boolean;
  }

  const {
    host,
    port,
    onHost,
    onPort,
    hostLabel,
    portLabel,
    portPlaceholder,
    hostOptional = false,
    portOptional = false,
    withPort = true,
  }: Props = $props();
</script>

<div class={FIELD_ROW_CLASS}>
  <InputField
    value={host}
    oninput={onHost}
    label={hostLabel ?? t("HOST")}
    optional={hostOptional}
    singleLine
    url
    class={FIELD_WIDE_CLASS}
  />
  {#if withPort}
    <InputField
      value={port}
      oninput={onPort}
      label={portLabel ?? t("PORT")}
      placeholder={portPlaceholder}
      optional={portOptional}
      singleLine
      integer
      class={FIELD_PORT_CLASS}
    />
  {/if}
</div>
