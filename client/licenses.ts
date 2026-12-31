import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { Plugin } from "vite";
import type { LicensedPackage } from "./src/lib/services/licensesApi.ts";

type Manifest = Record<string, any>;

const ROOT = dirname(fileURLToPath(import.meta.url));
const MODULES = join(ROOT, "node_modules");
const RUST = join(ROOT, "src-tauri");
const GRADLE = join(RUST, "gen", "android", "app", "build.gradle.kts");
const FILE = "licenses.json";
const LICENSE_FILE = /^(licen[cs]es?|copying|notice|unlicense|third[-_]party.*)([-_.].*)?$/i;
const HEADING = /^(the )?[\w.\- ]{1,30} licen[cs]e\b.{0,20}$/i;
const PACKAGE_PATH = /.*\/node_modules\/((?:@[^/]+\/)?[^/?]+)/;
const ICON_SET = /~icons\/([^/]+)\//;
const GRADLE_LIBRARY = /implementation\("([^:"]+):([^:"]+):([^"]+)"\)/g;
const UNIVERSAL_MAC = "universal-apple-darwin";
const APPLE_SILICON = "aarch64-apple-darwin";
const CARGO_OUTPUT = 64 * 1024 * 1024;
const APACHE = "Apache-2.0";

const ANDROID_LICENSES: [RegExp, string, string][] = [
  [/^com\.google\.android\.gms:play-services-code-scanner$/, "ML Kit Terms of Service", "https://developers.google.com/ml-kit/terms"],
  [/^com\.google\.android\.gms:/, "Android SDK License", "https://developer.android.com/studio/terms.html"],
  [/^androidx\./, APACHE, "https://developer.android.com/jetpack/androidx"],
  [/^com\.google\.android\.material:/, APACHE, "https://github.com/material-components/material-components-android"],
  [/^com\.squareup\.okhttp3:/, APACHE, "https://github.com/square/okhttp"],
];

const json = (path: string): Manifest => JSON.parse(readFileSync(path, "utf8"));

const webUrl = (repository: unknown): string => {
  const raw = typeof repository === "string" ? repository : ((repository as Manifest | undefined)?.url ?? "");
  const url = raw.replace(/^git\+/, "").replace(/^git:/, "https:").replace(/\.git$/, "");
  if (/^https?:/.test(url)) return url;
  return url ? `https://github.com/${url.replace(/^github:/, "")}` : "";
};

class Notices {
  readonly packages = new Map<string, LicensedPackage>();
  readonly texts = new Map<string, string>();

  add(folder: string | null, notice: Omit<LicensedPackage, "texts">) {
    const key = `${notice.name}@${notice.version}`;
    if (this.packages.has(key)) return;
    const texts = folder ? this.#read(folder) : [];
    const heading = this.texts.get(texts[0])?.split("\n")[0].trim() ?? "";
    this.packages.set(key, { ...notice, license: notice.license || (HEADING.test(heading) ? heading : ""), texts });
  }

  #read(folder: string): string[] {
    const files = readdirSync(folder, { withFileTypes: true }).filter((file) => file.isFile() && LICENSE_FILE.test(file.name));
    return files.map(({ name }) => {
      const text = readFileSync(join(folder, name), "utf8").replaceAll("\r\n", "\n").trim();
      const id = createHash("sha256").update(text).digest("hex").slice(0, 12);
      this.texts.set(id, text);
      return id;
    });
  }

  toJSON() {
    const packages = [...this.packages.values()].sort((one, other) => one.name.localeCompare(other.name));
    return { packages, texts: Object.fromEntries(this.texts) };
  }
}

const addModule = (notices: Notices, name: string): Manifest | null => {
  const folder = join(MODULES, name);
  if (!existsSync(join(folder, "package.json"))) return null;
  const manifest = json(join(folder, "package.json"));
  notices.add(folder, {
    name,
    version: manifest.version ?? "",
    license: typeof manifest.license === "string" ? manifest.license : (manifest.license?.type ?? ""),
    url: webUrl(manifest.repository) || manifest.homepage || "",
  });
  return manifest;
};

const addDeclared = (notices: Notices, names: string[], seen = new Set<string>()) => {
  for (const name of names) {
    if (seen.has(name)) continue;
    seen.add(name);
    addDeclared(notices, Object.keys(addModule(notices, name)?.dependencies ?? {}), seen);
  }
};

const moduleOf = (id: string): string | null => {
  const icons = ICON_SET.exec(id)?.[1];
  return icons ? `@iconify-json/${icons}` : (PACKAGE_PATH.exec(id.replaceAll("\\", "/"))?.[1] ?? null);
};

const addCrates = (notices: Notices, target: string) => {
  const platform = target === UNIVERSAL_MAC ? APPLE_SILICON : target;
  const args = ["metadata", "--format-version", "1", "--locked", "--filter-platform", platform];
  const { packages, resolve } = JSON.parse(execFileSync("cargo", args, { cwd: RUST, encoding: "utf8", maxBuffer: CARGO_OUTPUT }));
  const crates = new Map<string, Manifest>(packages.map((crate: Manifest) => [crate.id, crate]));
  const nodes = new Map<string, Manifest>(resolve.nodes.map((node: Manifest) => [node.id, node]));
  const shipped = new Set<string>([resolve.root]);
  for (const id of shipped) {
    for (const { pkg, dep_kinds } of nodes.get(id)?.deps ?? []) {
      if (dep_kinds.some(({ kind }: Manifest) => kind === null)) shipped.add(pkg);
    }
  }
  shipped.delete(resolve.root);
  for (const id of shipped) {
    const { name, version, license, repository, manifest_path } = crates.get(id) as Manifest;
    notices.add(dirname(manifest_path), { name, version, license: license ?? "", url: webUrl(repository) });
  }
};

const addAndroid = (notices: Notices) => {
  for (const [, group, artifact, version] of readFileSync(GRADLE, "utf8").matchAll(GRADLE_LIBRARY)) {
    const name = `${group}:${artifact}`;
    const known = ANDROID_LICENSES.find(([pattern]) => pattern.test(name));
    if (!known) throw new Error(`${name} has no license in licenses.ts`);
    notices.add(null, { name, version, license: known[1], url: known[2] });
  }
};

const addNative = (notices: Notices) => {
  const target = process.env.TAURI_ENV_TARGET_TRIPLE;
  if (target) addCrates(notices, target);
  if (process.env.TAURI_ENV_PLATFORM === "android") addAndroid(notices);
};

const workerModules = new Set<string>();

export const workerLicenses = (): Plugin => ({
  name: "worker-licenses",
  generateBundle() {
    for (const id of this.getModuleIds()) workerModules.add(id);
  },
});

/** Serves the licenses of everything the app ships, read from the packages themselves. */
export const licenses = (carried: string[]): Plugin => ({
  name: "licenses",
  configureServer(server) {
    server.middlewares.use(`/${FILE}`, (_request, response) => {
      const notices = new Notices();
      addDeclared(notices, Object.keys(json(join(ROOT, "package.json")).dependencies));
      addNative(notices);
      response.setHeader("Content-Type", "application/json");
      response.end(JSON.stringify(notices));
    });
  },
  generateBundle() {
    const notices = new Notices();
    const bundled = new Set([...this.getModuleIds(), ...workerModules].map(moduleOf).filter((name) => name !== null));
    for (const name of bundled) addModule(notices, name);
    addDeclared(notices, carried);
    addNative(notices);
    this.emitFile({ type: "asset", fileName: FILE, source: JSON.stringify(notices) });
  },
});
