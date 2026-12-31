<script lang="ts">
  import ExternalLink from "@lucide/svelte/icons/external-link";
  import Link2 from "@lucide/svelte/icons/link-2";
  import { t } from "$lib/i18n/index.svelte";
  import { copyText } from "$lib/platform/clipboard";
  import MenuItem from "./MenuItem.svelte";

  interface Props {
    href: string;
    onOpen: () => void;
  }

  const { href, onOpen }: Props = $props();
</script>

<MenuItem icon={ExternalLink} text={t("OPEN")} onclick={onOpen} />
<MenuItem icon={Link2} text={t("COPY_LINK")} onclick={() => void copyText(href)} />
