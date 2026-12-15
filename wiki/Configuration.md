## Optional tools

The Claude Code CLI is the only requirement on top of the `cconnect` command. A
handful of features use a program of their own, worth installing if you want the
full set; none of them is needed to start the server.

- **Tailscale** — the `expose tailscale` mode and its QR pairing. Without it
  you're limited to local access, unless you front the backend yourself.
- **Caddy** (or nginx, or any reverse proxy) — the `expose caddy` mode. It's a
  service you configure and leave running; CConnect never starts or stops it.
- **git** — the Claude screen clones plugin marketplaces with it, and Project
  files shows a repository's changes, diffs and commits through it.
- **rar** — compressing to `.rar` in the file manager: WinRAR on Windows, the
  `rar` package on Debian and Ubuntu, Homebrew's `rar` on macOS. Opening and
  extracting `.rar`, and every other format, works out of the box.
- **Node.js** — the ACP agents the catalog ships as npm packages. Python ones
  install with **uv** when it is on the `PATH`, and with pip otherwise.
- **ssh** — the OpenSSH client opens the tunnel of a database connection that
  only another machine can reach. It signs in with a key or an agent, never a
  password. The database drivers are installed by the Databases panel when a
  connection needs one.

## Configuration

Everything the backend reads comes from environment variables, taken from the
process or from `~/.cconnect/data/config/.env`. None of them is required for a
plain local run.

| Variable | Default | What it does |
|---|---|---|
| `PORT` | `8723` | Port the backend binds to |
| `CCONNECT_DATA_DIR` | `~/.cconnect/data` | Everything the backend keeps — settings, agents, database connections, accounts, your prompts, logs, the shared folder and the trash. Point it at another drive and all of it moves |
| `CCONNECT_CACHE_DIR` | `~/.cconnect/cache` | What it can rebuild on its own |
| `CCONNECT_SHARED_DIR` | `<data>/shared` | The drop folder on its own. Point two backends at the same one and both serve the same files |
| `CLAUDE_PROJECTS_DIR` | `~/.claude/projects` | Where Claude Code keeps its sessions |
| `DEFAULT_CWD` | your home folder | Directory a chat starts in when neither the app nor the connection picks one |
| `AI_WORKDIR` | `<data>/state/internal_task` | Throwaway cwd for the internal helper actions (titles, quick questions), kept out of your history |
| `DEFAULT_MODEL` | `default` | Model used when the app doesn't override it |
| `DEFAULT_EFFORT` | `xhigh` | Same, for the effort level |
| `DEFAULT_PERMISSION_MODE` | `bypassPermissions` | Same, for the permission mode |
| `PUBLIC_ACCESS_TOKEN` | — | Bearer token for `expose`; generated and saved on first use, and only used while an expose mode is active |
| `PUBLIC_HOSTNAME` | — | Hostname your proxy serves, for `expose caddy`. `--public-host` on the command line wins over it |
| `PUBLIC_URL` | — | Public address the backend reports in `/api/health`. Set by `cconnect` when it exposes the server, so you rarely write it yourself |
| `SECURITY_KEY` | — | Unlocks the terminal, the files git ignores, committing from the project panel, deleting a pack from the server, an ACP agent's environment variables, the saved database connections and their drivers, Devices, Connections, Claude's tools for the three, YOLO, and Claude reading or editing the server's own `.env`. Generated and saved on first start, then printed on every start; `cconnect key --rotate` replaces it. It is the only gate |
| `BROWSER_EXECUTABLE` | autodetected | Chromium the browser pane drives. Falls back to Chrome, Chromium or Edge, whichever is installed |
| `BROWSER_DEBUG_PORT` | `9333` | Remote debugging port it is launched with |
| `BROWSER_HEADLESS` | `1` | Runs it without a window; set `0` to watch the real browser on the server |
| `BROWSER_QUALITY` | `70` | JPEG quality of the streamed frames. Lower it on a slow link |
| `BROWSER_PROFILE_DIR` | `<cache>/browser` | Its own profile, so it never touches the one you browse with |
