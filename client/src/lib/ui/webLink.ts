import { isInstallLink } from "$lib/data/installRequest";
import { settings } from "$lib/data/settings.svelte";
import { openExternal } from "$lib/platform";
import { installOffers } from "$lib/screens/install/installOffers.svelte";

export const EXTERNAL_LINK = /^(https?|mailto|tel):/i;

export const WEB_LINK = /^https?:/i;

export const openWebLink = (url: string, picked: boolean, ask: (url: string) => void) => {
  if (isInstallLink(url)) installOffers.offerLink(url);
  else if (picked || !settings.confirmExternalLinks) openExternal(url);
  else ask(url);
};
