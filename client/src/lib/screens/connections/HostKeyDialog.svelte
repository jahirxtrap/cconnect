<script lang="ts">
  import type { HostKeyQuestion } from "$lib/data/connectionModels";
  import { t } from "$lib/i18n/index.svelte";
  import ConfirmDialog from "$lib/ui/ConfirmDialog.svelte";

  interface Props {
    question: HostKeyQuestion;
    onAnswered: () => void;
  }

  const { question, onAnswered }: Props = $props();

  const answer = (trusted: boolean) => {
    question.answer(trusted);
    onAnswered();
  };
</script>

<ConfirmDialog
  title={question.host.name || question.host.host}
  text={t("SSH_KEY_CHANGED", question.host.host, question.fingerprint)}
  confirmLabel={t("SSH_KEY_TRUST_CONFIRM")}
  danger
  onConfirm={() => answer(true)}
  onDismiss={() => answer(false)}
/>
