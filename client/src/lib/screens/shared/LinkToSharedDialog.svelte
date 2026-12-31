<script lang="ts">
  import { untrack } from "svelte";
  import { navigation } from "$lib/app/navigation.svelte";
  import { stemOf } from "$lib/data/archives";
  import { chatListFor } from "$lib/data/chatList.svelte";
  import { KeyGate, keyRefused } from "$lib/data/keyGate.svelte";
  import { projectNameOf } from "$lib/data/models";
  import { fileNameOf } from "$lib/data/paths";
  import { t } from "$lib/i18n/index.svelte";
  import { backend, lockedProjectOf } from "$lib/services/backend.svelte";
  import { linkToShared } from "$lib/services/sharedApi";
  import Button from "$lib/ui/Button.svelte";
  import CompactDialog, { DIALOG_FORM_CLASS } from "$lib/ui/CompactDialog.svelte";
  import ErrorText from "$lib/ui/ErrorText.svelte";
  import FactList from "$lib/ui/FactList.svelte";
  import { floatNotice } from "$lib/ui/floatNotice.svelte";
  import InputField from "$lib/ui/InputField.svelte";

  interface Props {
    source: string;
    project: string;
    onDismiss: () => void;
  }

  const { source, project, onDismiss }: Props = $props();

  const gate = new KeyGate();
  const needed = gate.needsKey();
  const original = untrack(() => fileNameOf(source));

  let name = $state(original);
  let key = $state("");
  let busy = $state(false);
  let failed = $state(false);

  const asksKey = $derived(needed || gate.asking);
  const filled = $derived(!!name.trim() && (!asksKey || !!key.trim()));
  const owner = $derived(lockedProjectOf(backend.active) || project);
  const projectName = $derived(projectNameOf(chatListFor(backend.active)?.projects ?? [], owner));
  const error = $derived(gate.rejected ? t("SECURITY_KEY_REJECTED") : failed ? t("ACTION_FAILED") : null);

  const create = async () => {
    if (gate.asking) return gate.confirm(key.trim());
    busy = true;
    failed = false;
    if (needed) gate.offer(key.trim());
    const result = await gate.run((secret, profile) => linkToShared(profile, secret, { source, project: owner, name: name.trim() }));
    busy = false;
    const path = result.data?.path;
    if (!result.ok || !path) {
      failed = !keyRefused(result);
      return;
    }
    onDismiss();
    floatNotice.tell(
      t("LINKED_TO_SHARED", fileNameOf(path)),
      navigation.reaches("/shared") ? { label: t("OPEN"), run: () => navigation.openShared(path) } : null,
    );
  };

  const dismiss = () => {
    gate.dismiss();
    onDismiss();
  };
</script>

<CompactDialog title={t("LINK_TO_SHARED")} description={t("LINK_TO_SHARED_DESCRIPTION")} onDismiss={dismiss}>
  {#snippet buttons()}
    <Button onclick={dismiss} variant="outlined">{t("CANCEL")}</Button>
    <Button onclick={() => void create()} enabled={filled && (!busy || gate.asking)} needsServer>{t("CREATE")}</Button>
  {/snippet}
  <div class={DIALOG_FORM_CLASS}>
    <InputField value={name} oninput={(value) => (name = value)} label={t("NAME")} singleLine autoselect={stemOf(original)} />
    {#if asksKey}
      <InputField value={key} oninput={(value) => (key = value)} label={t("SECURITY_KEY")} singleLine secret />
    {/if}
    {#if error}
      <ErrorText text={error} />
    {/if}
    <FactList
      rows={[
        { label: t("FILE"), text: source },
        { label: t("PROJECT"), text: projectName },
      ]}
    />
  </div>
</CompactDialog>
