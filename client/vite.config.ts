import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";
import Icons from "unplugin-icons/vite";
import { defineConfig, loadEnv, searchForWorkspaceRoot, type Plugin } from "vite";
import { ENGINE_LIBRARIES, engines } from "./engines.ts";
import { licenses, workerLicenses } from "./licenses.ts";

const SUPPORTED_SERVER = ">=2.7.0";

const mobileHost = process.env.TAURI_DEV_HOST;

const builtinPacks = fileURLToPath(new URL("../backend/core/packs", import.meta.url));

const { version } = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8"));

const OLD_FONT_FORMATS = /,\s*url\([^)]+\.(?:woff|ttf)\)\s*format\("[a-z]+"\)/g;

const modernFonts = (): Plugin => ({
  name: "modern-fonts",
  enforce: "pre",
  transform: (code, id) => (/\/katex(?:\.min)?\.css/.test(id) ? { code: code.replace(OLD_FONT_FORMATS, ""), map: null } : null),
});

const SPACING = /calc\(var\(--spacing\)\s*\*\s*(-?)([\d.]+)\)|var\(--spacing\)/g;

const pixelGrid = (): Plugin => ({
  name: "pixel-grid",
  transform(code, id) {
    if (!/\.css(?:$|\?)/.test(id)) return null;
    const steps = new Map<string, string>();
    const snapped = code.replace(SPACING, (_match, minus: string = "", step: string = "1") => {
      const name = `--step-${step.replace(".", "_")}`;
      steps.set(name, `calc(var(--spacing) * ${step})`);
      return minus ? `calc(var(${name}) * -1)` : `var(${name})`;
    });
    if (!steps.size) return null;
    const root = (sized: (size: string) => string) =>
      `:root { ${[...steps].map(([name, size]) => `${name}: ${sized(size)};`).join(" ")} }`;
    const rounded = root((size) => `round(${size}, var(--px-grid, 1px))`);
    return { code: `${snapped}\n${root((size) => size)}\n@supports (width: round(1px, 1px)) { ${rounded} }`, map: null };
  },
});

const reloadOnState = (): Plugin => ({
  name: "reload-on-state",
  hotUpdate({ file, modules }) {
    if (this.environment.name !== "client" || !modules.length || !/\.(?:[jt]s|json)$/.test(file)) return;
    this.environment.hot.send({ type: "full-reload" });
    return [];
  },
});

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), "GOOGLE_");
  const packaged = !!process.env.TAURI_ENV_PLATFORM && process.env.TAURI_ENV_DEBUG !== "true";
  const develop = process.env.TAURI_ENV_PLATFORM ? !packaged : command === "serve";

  return {
    plugins: [svelte(), tailwindcss(), Icons({ compiler: "svelte" }), modernFonts(), pixelGrid(), reloadOnState(), engines(packaged), licenses(packaged ? ENGINE_LIBRARIES : [])],
    worker: { plugins: () => [workerLicenses()] },
    define: {
      __APP_VERSION__: JSON.stringify(version),
      __DEVELOP_BUILD__: JSON.stringify(develop),
      __SUPPORTED_SERVER__: JSON.stringify(SUPPORTED_SERVER),
      __GOOGLE_OAUTH__: JSON.stringify({
        desktopId: env.GOOGLE_CLIENT_ID_DESKTOP ?? "",
        desktopSecret: env.GOOGLE_CLIENT_SECRET_DESKTOP ?? "",
        webId: env.GOOGLE_CLIENT_ID_WEB ?? "",
      }),
    },
    resolve: {
      alias: { $lib: fileURLToPath(new URL("./src/lib", import.meta.url)) },
    },
    clearScreen: false,
    optimizeDeps: { entries: ["index.html"] },
    server: {
      host: mobileHost || false,
      port: 1420,
      strictPort: true,
      ws: mobileHost ? { protocol: "ws", host: mobileHost, port: 1421 } : undefined,
      fs: { allow: [searchForWorkspaceRoot(process.cwd()), builtinPacks] },
      watch: { ignored: ["**/src-tauri/**"] },
    },
    build: { target: "es2022" },
  };
});
