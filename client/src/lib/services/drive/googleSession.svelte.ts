import { MILLIS_PER_MINUTE } from "$lib/data/time";
import { secureStore } from "$lib/platform/secureStorage";
import { fetchUser, type DriveUser } from "./driveApi";
import {
  canRenewSilently,
  cancelConnect,
  connectTokens,
  refreshTokens,
  revokeTokens,
  silentTokens,
  type Tokens,
} from "./oauth";

const KEY = "drive.session";
const EXPIRY_MARGIN_MS = MILLIS_PER_MINUTE;

interface Stored {
  refresh: string;
  user: DriveUser | null;
  access?: string;
  expiresAt?: number;
}

const usable = (session: Stored | null): boolean =>
  !!session?.access && Date.now() < (session.expiresAt ?? 0) - EXPIRY_MARGIN_MS;

class GoogleSession {
  connecting = $state(false);
  #failed = $state(false);
  #expired = $state(false);

  readonly #stored = $derived(secureStore.get<Stored | null>(KEY, null));
  readonly user = $derived(this.#stored?.user ?? null);
  readonly ready = $derived(
    !this.#failed && (!!this.#stored?.refresh || canRenewSilently() || usable(this.#stored)),
  );
  readonly connected = $derived(this.user !== null);

  async connect(): Promise<boolean> {
    this.connecting = true;
    const tokens = await connectTokens();
    const adopted = tokens !== null && (await this.#adopt(tokens));
    this.connecting = false;
    return adopted;
  }

  cancel() {
    void cancelConnect();
  }

  async access(interactive: boolean): Promise<string> {
    const token = await this.token();
    if (token || !interactive) return token;
    return (await this.connect()) ? this.token() : "";
  }

  async renew(interactive: boolean): Promise<string> {
    this.#expired = true;
    return this.access(interactive);
  }

  async token(): Promise<string> {
    const stored = this.#stored;
    if (!this.#expired && usable(stored)) return stored?.access ?? "";
    const refresh = stored?.refresh ?? "";
    const tokens = refresh ? await refreshTokens(refresh) : await silentTokens();
    if (!tokens) {
      this.#failed = true;
      return "";
    }
    this.#keep(tokens, this.user);
    return tokens.accessToken;
  }

  async disconnect() {
    const stored = this.#stored;
    const token = stored?.access || stored?.refresh;
    this.#failed = true;
    secureStore.set(KEY, null);
    if (token) await revokeTokens(token);
  }

  async #adopt(tokens: Tokens): Promise<boolean> {
    const user = await fetchUser(tokens.accessToken);
    if (!user) return false;
    this.#keep(tokens, user);
    return true;
  }

  #keep(tokens: Tokens, user: DriveUser | null) {
    this.#failed = false;
    this.#expired = false;
    secureStore.set<Stored>(KEY, {
      refresh: tokens.refreshToken || (this.#stored?.refresh ?? ""),
      user,
      access: tokens.accessToken,
      expiresAt: tokens.expiresAt,
    });
  }
}

export const googleSession = new GoogleSession();
