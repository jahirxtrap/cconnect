import { isTauri } from "$lib/platform";

declare const __GOOGLE_OAUTH__: {
  desktopId: string;
  desktopSecret: string;
  webId: string;
};

export const GOOGLE_OAUTH = __GOOGLE_OAUTH__;

export const DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file";

export const googleClientId = (): string => (isTauri ? GOOGLE_OAUTH.desktopId : GOOGLE_OAUTH.webId);

export const driveAvailable = (): boolean => googleClientId() !== "";
