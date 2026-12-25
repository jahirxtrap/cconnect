import { http } from "./http";

export interface LicensedPackage {
  name: string;
  version: string;
  license: string;
  url: string;
  texts: string[];
}

export interface Licenses {
  packages: LicensedPackage[];
  texts: Record<string, string>;
}

const APP_LICENSES = "/licenses.json";

export const appLicenses = async (): Promise<Licenses | null> => {
  const response = await fetch(APP_LICENSES).catch(() => null);
  return response?.ok ? ((await response.json().catch(() => null)) as Licenses | null) : null;
};

export const serverLicenses = (): Promise<Licenses | null> => http.get<Licenses>("/system/licenses");
