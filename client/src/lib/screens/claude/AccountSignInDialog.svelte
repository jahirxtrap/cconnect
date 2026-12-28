<script lang="ts">
  import { untrack } from "svelte";
  import { t } from "$lib/i18n/index.svelte";
  import type { AccountsApi } from "$lib/services/accountsApi";
  import type { LabeledOption } from "$lib/services/capabilitiesApi";
  import SignInDialog from "./SignInDialog.svelte";

  interface Props {
    account: LabeledOption;
    api: AccountsApi;
    onDone?: () => void;
    onDismiss: () => void;
  }

  const { account, api, onDone, onDismiss }: Props = $props();

  let url = $state("");
  let busy = $state(true);
  let error = $state<string | null>(null);
  let closed = false;

  const begin = async () => {
    busy = true;
    url = (await api.startLogin(account.id)) ?? "";
    busy = false;
    if (closed) void api.cancelLogin(account.id);
    else if (!url) error = t("ACCOUNT_LOGIN_FAILED");
  };

  const submit = async (code: string) => {
    busy = true;
    error = null;
    if (await api.submitCode(account.id, code)) {
      onDone?.();
      if (!closed) onDismiss();
      return;
    }
    if (closed) return;
    error = t("ACCOUNT_LOGIN_FAILED");
    await begin();
  };

  const dismiss = () => {
    closed = true;
    void api.cancelLogin(account.id);
    onDismiss();
  };

  untrack(() => void begin());
</script>

<SignInDialog
  title={account.label}
  confirmLabel={t("ACCOUNT_LOGIN")}
  hint={t("ACCOUNT_LOGIN_HINT")}
  {url}
  field={t("ACCOUNT_CODE")}
  {busy}
  {error}
  onSubmit={(code) => void submit(code)}
  onDismiss={dismiss}
/>
