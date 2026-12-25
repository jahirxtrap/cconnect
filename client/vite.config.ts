import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";
import Icons from "unplugin-icons/vite";
import { defineConfig, loadEnv, searchForWorkspaceRoot } from "vite";
import { licenses } from "./licenses.ts";

const SUPPORTED_SERVER = ">=2.6.1";

const mobileHost = process.env.TAURI_DEV_HOST;

const builtinPacks = fileURLToPath(new URL("../backend/core/packs", import.meta.url));

const { version } = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8"));

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), "GOOGLE_");
  const develop = process.env.TAURI_ENV_PLATFORM ? process.env.TAURI_ENV_DEBUG === "true" : command === "serve";

  return {
    plugins: [svelte(), tailwindcss(), Icons({ compiler: "svelte" }), licenses()],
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
      hmr: mobileHost ? { protocol: "ws", host: mobileHost, port: 1421 } : undefined,
      fs: { allow: [searchForWorkspaceRoot(process.cwd()), builtinPacks] },
      watch: { ignored: ["**/src-tauri/**"] },
    },
    build: { target: "es2022" },
  };
});
