<p align="center">
  <img src="https://raw.githubusercontent.com/jahirxtrap/cconnect/master/.github/assets/banner.png" alt="CConnect" width="760">
</p>

Self-hosted workspace for **Claude Code** and other AI agents. Run the server on your PC, a VPS or
a phone and drive what it reaches — chats, files, projects, databases, Android and iPhone devices,
a terminal and a browser — from an Android app, a desktop app for Windows, Linux and macOS, or any
browser, locally over Tailscale or publicly over a Tailscale Funnel.

<p align="center">
  <a href="https://cconnect.dev">Website</a> ·
  <a href="https://app.cconnect.dev">Web app</a> ·
  <a href="https://github.com/jahirxtrap/cconnect/releases/latest">Download</a> ·
  <a href="https://github.com/jahirxtrap/cconnect/wiki">Wiki</a>
</p>

```
[Android / Desktop / Web client] ──HTTP/WS──> [Backend :8723 on a PC, VPS or phone] ──Agent SDK / ACP──> [Claude Code / ACP agents]
```

---

## Install

```bash
curl -fsSL https://cconnect.dev/install.sh | sh     # macOS, Linux, WSL
```

```powershell
irm https://cconnect.dev/install.ps1 | iex          # Windows PowerShell
```

It installs [uv](https://docs.astral.sh/uv/) if it is missing, brings the Python the server needs and
leaves the `cconnect` command on your PATH. Its data lives in `~/.cconnect/data`; the conversations
stay with the Claude CLI, in `~/.claude`. On an Android phone it runs from
[Termux](https://termux.dev), inside a Debian or Ubuntu installed with `proot-distro`, with the Linux
command; the [wiki](https://github.com/jahirxtrap/cconnect/wiki/Getting-started) has the steps.

Run `cconnect`, open the app and add the server under **Settings → Environments** — on a phone, scan
the QR the server prints. The apps are on the
[latest release](https://github.com/jahirxtrap/cconnect/releases/latest) and the web app is at
[app.cconnect.dev](https://app.cconnect.dev). The installers aren't signed, so the first launch asks
once: **More info** on Windows, **Privacy & Security → Open anyway** on macOS.

<details>
<summary><b>Commands</b></summary>

| Command | What it does |
|---|---|
| `cconnect` | Serve on this machine and its network |
| `cconnect expose tailnet` | Serve over HTTPS to your tailnet only, no token |
| `cconnect expose tailscale` | Publish over the internet through a Tailscale Funnel |
| `cconnect expose caddy --public-host cc.example.com` | Publish behind a proxy you already run |
| `cconnect run --detach`, `cconnect stop` | Leave it serving after the terminal closes |
| `cconnect run --port 9000` | Serve on another port than 8723, also with `expose` |
| `cconnect restart` | Restart the backend that is running |
| `cconnect status` | Version, where the data lives, what is running |
| `cconnect clients` | The apps connected right now, with their version and address |
| `cconnect logs`, `cconnect logs -f` | Print the server log, `-f` to keep following it |
| `cconnect doctor` | Check the Claude CLI, the SDK, Node.js, Tailscale and the port |
| `cconnect -v` | Print the version |
| `cconnect update` | Upgrade to the latest release |
| `cconnect key` | Print the security key, `--rotate` to replace it |
| `cconnect list`, `cconnect list projects` | The chats, projects or accounts of this server |
| `cconnect send "Chat" "Message"` | Write to a chat and print its answer, `--new --project <name>` to open one, `--file` to attach one |

</details>

## Reaching your server

- **Local.** `cconnect` serves on port 8723 with no auth. The desktop app or a browser on the same
  machine use `http://localhost:8723`; your other devices reach it over Tailscale at the machine's
  `100.x.x.x` address.
- **Tailnet.** `cconnect expose tailnet` serves HTTPS with a real certificate, only to the devices
  on your tailnet, still with no token.
- **Tailscale Funnel.** `cconnect expose tailscale` publishes it on the internet behind a token,
  printed with a QR for the phone to scan.
- **Your own proxy.** `cconnect expose caddy` does the same behind Caddy or any reverse proxy, a
  natural fit for a VPS.

`--detach` keeps it running after the terminal closes, and the desktop app can start and stop it
for you from **Settings → Local server**. The web app only reaches a server over HTTPS, so it pairs
with the tailnet mode or a public one.

---

## Features

### Chat

- **Tabs and panels.** Several chats at once, each with its own project and environment; chats and
  ACP agents open in either panel, and the tabs come back when you reopen the app.
- **Companion.** A small window that stays on top of the others, with your chats and the views you
  use most. It folds into a circle that tells you when a chat needs you, and on Android it is a
  bubble.
- **Queue.** Send while Claude is still working: messages are held, run in order and survive a reload.
- **Notifications.** Ask Claude to tell you when something ends or at a given time, on the devices
  that have the chat open, allow or deny a permission from the notification itself, and choose on
  each device the ones it takes.
- **Replies and captures.** Answer a message, just a part of it, a photo, a file or the lines Claude
  changed in one, and jump back to it from the quote, or turn a reply into an image to share.
- **Shell commands.** A message that starts with `!` runs on the server with the terminal's shell,
  and Claude reads the output and answers.
- **Subagents, workflows and reviews.** `@` lists your subagents and hands the message to one of
  them, a workflow shows what each of its agents is doing, and a code review lists its findings, each
  opening on what changed there.
- **Chats that write to each other.** Claude messages another chat by its name, also a closed one,
  which starts in the background, or one on another of your servers, opens new ones and sends files
  along, and `cconnect send` does it from a terminal or over SSH.
- **Questions as forms.** Claude asks with choices, fields and toggles, and answers with galleries,
  audio, PDFs, office documents, ebooks, live previews, drawings and cards for the files it hands
  you.
- **Attachments.** Files, photos and captures of your screen, whole or cropped, land on the server
  before the prompt runs, and images reach Claude as real vision input.
- **Rewind and fork.** Take a conversation back to any point, with a preview of what changes on
  disk, or copy it into a new chat.
- **Listen and dictate.** Replies read aloud with the system's voices, and the microphone writes as
  you speak.
- **Persistent sessions.** A chat keeps its Claude process between turns, so replies start at once
  and background tasks keep running, each listed in the header with a button to stop it, beside what
  is scheduled for later, with when it runs next and a button to cancel it.
- **Your settings, from the app.** Model, effort, Ultracode, permission mode with YOLO and how much
  of each turn you see, down to a simple mode, with a ring that tracks the context and your plan's
  limits.
- **Code mode.** Claude writes a program that calls its tools instead of calling them one by one,
  and each program shows as a Script row with its calls inside.
- **In a terminal.** Chats can open as Claude Code itself in a terminal on the server, with
  CConnect's tools, and switch back to the app's view at any time.

### Agents

- **Claude Code, managed.** The CLI and its updates, plugins and marketplaces, MCP servers, skills,
  memories, the output styles, commands and agents you write, and a user prompt of your own.
  Claude can install, update and turn its extensions on or off for you too.
- **Install from a link.** MCP servers, plugins, agents and packs from a web page, a message or a
  card Claude offers. See [Install links](https://github.com/jahirxtrap/cconnect/wiki/Install-links).
- **Accounts and providers.** Several Claude logins on one server, sharing one sign-in to each MCP
  server, and providers such as Ollama,
  OmniRoute or NanoGPT for other models, whether they speak Anthropic's API or OpenAI's, with their
  image, video and audio models making pictures, clips and sound in the chat.
- **ACP agents and delegation.** Copilot, Codex, Gemini and other agents in chats of their own, in
  the app's view or in a terminal, and Claude can hand a task to one of them or to another of your
  accounts.
- **Mods.** Panes, a band and status lines from Claude Code mods, drawn in CConnect's own style.
- **Plan usage.** Your session and weekly limits, with their reset times, and what the usage went to.

### Files and code

- **Shared files.** A file manager over the server's shared folder: upload with progress, organize,
  and preview images (HEIC, PSD and camera raw too), video, audio, PDF, Word, Excel, PowerPoint,
  OpenDocument and RTF, ebooks, Markdown, code, HTML and SQLite or DuckDB databases, full screen, over
  the panel or beside the chat, with audio and video in CConnect's own player, which goes on behind
  another tab, converts as it plays what a browser cannot decode and which the system's media controls
  also drive, and each file's details under Information. Archives open like folders, also with a
  password. What Claude writes there arrives as a card in the chat, and
  each project's `temp` folder deletes what lands in it when its time comes, saying when inside every
  folder it holds.
- **Project files.** Browse the chat's project with git colours and each change painted on its
  lines, then commit, pull and push from the same panel.
- **Databases.** Over fifty engines (SQLite, PostgreSQL, MySQL, MariaDB, SQL Server, Oracle, DuckDB,
  Snowflake, BigQuery, ClickHouse, Databricks and the rest of SQLAlchemy's dialects) plus any
  SQLAlchemy URL, through an SSH tunnel when only another machine reaches them, with each driver
  installed from the app. A connection without a database lists every database on the server and
  loads one only when it is opened, and a database file in the shared folder or a project opens in
  its preview. Tables open in a paged grid with sorting and a WHERE filter, rows are edited in a
  form, a SQL console runs anything else, a table or a query exports to CSV, and a table, a schema or
  the whole database exports as SQL with its structure. On a public server the saved connections
  open with the security key, and Claude gets them as tools in turns sent with it: it queries,
  in the schema it names, changes data, exports, manages connections and drivers, and each query
  shows in the chat with its rows.
- **Notes.** A Markdown editor with formatting, search, syntax highlighting, formulas and diagrams.

### Devices

- **Android.** The phones, tablets and emulators the server reaches with adb, listed as they
  appear: plugged in over USB, paired over Wi‑Fi with a QR code or a pairing code and found again on
  their own, or started from the machine's Android SDK, where the app also creates emulators from
  Google's system images. Tapping one mirrors its screen live through
  scrcpy, with touch, keyboard, the navigation keys, rotation, screenshots, APK installs and logcat,
  and its files, on the phone, an SD card or a USB drive, open in the same file manager as Shared:
  preview, upload, save, move, copy, rename and delete, or save one to Shared to use it in a chat.
  The server uses the adb it has, or downloads adb and scrcpy's server with one tap; nothing else is
  bundled.
- **iPhone.** The iPhones plugged into the server, with their screen live, touch and buttons,
  screenshots, IPA installs and the system log. The computer an iPhone is plugged into can offer it
  on the network, so another CConnect uses it by its address. The control CConnect installs on the
  iPhone is signed with an App Store Connect key and renewed before it expires.
- **On a public server.** The panel opens with the security key, and Claude gets the same devices
  as tools in turns sent with it: list, screenshot, read what the screen holds, logcat, tap an element
  by its text or id and type, install and manage, on Android and iPhone alike.

### The machine

- **Monitor.** CPU, GPU, memory and disks, live. **Processes** shows what CConnect runs and
  stops any of it; **Server** shows the backend's version, how it is served, the connected
  devices and its logs; **Network** checks the connection, switches Wi-Fi and runs a speed test.
- **Terminal and SSH.** Shells on the server, in tabs that outlive the app, and an SSH client for
  your other machines.
- **Connections.** SSH hosts the server keeps, with a password or an SSH key it makes or imports, and
  through a WireGuard VPN when they need one, each with its terminal and its files in the same file
  manager as Shared, and the machines of your tailnet. The ports your chats and terminals have
  listening on the server are listed too: tap one to open it on your device, or open it to the
  internet on an address you can share. Claude runs commands and copies files on the hosts you allow.
- **Browser.** Pages on this device or on the server, with an ad blocker, a menu on links and
  pictures, and downloads that land on your device. Claude can open, read and capture pages on the
  server to check its own work.

### Make it yours

- **Themes and packs.** Light and dark themes, terminal colours, fonts, accents and chat
  backgrounds, installed from `.ccpack` packs. See [how to make one](https://github.com/jahirxtrap/cconnect/wiki/Packs).
- **Settings.** Searchable, in ten languages, with copies you can keep in Google Drive, and an
  optional Discord status.

---

## Optional tools

Only the Claude Code CLI is required. Each of these adds something, and the server runs without it.

- **Tailscale** — the tailnet and Funnel modes.
- **Caddy**, or any reverse proxy — the `expose caddy` mode.
- **git** — cloning plugin marketplaces, and the changes and commits in Project files.
- **rar** (RARLAB) — compressing to `.rar` in the file manager. Opening and extracting `.rar`
  needs nothing: the server reads them with the 7-Zip it ships.
- **Node.js** — ACP agents shipped as npm packages.
- **ssh**, the OpenSSH client: the tunnel of a database connection that only another machine can
  reach.

The speed test in Monitor, video thumbnails, the conversion of audio and video and `.7z` archives
come with the server.

## Configuration

Everything the backend reads comes from environment variables, taken from the process or from
`~/.cconnect/data/config/.env`. None of them is required for a plain local run.

<details>
<summary><b>Environment variables</b></summary>

| Variable | Default | What it does |
|---|---|---|
| `PORT` | `8723` | Port the backend binds to |
| `CCONNECT_DATA_DIR` | `~/.cconnect/data` | Everything the backend owns on disk and would carry to another machine — its database (settings, agents, database connections and what it keeps of your chats), accounts, your prompts, logs, the shared folder and the trash. Point it at another drive and the whole tree moves with it |
| `CCONNECT_CACHE_DIR` | `~/.cconnect/cache` | What it can rebuild on its own, beside the data folder rather than inside it, so copying the data folder never drags it along |
| `CCONNECT_SHARED_DIR` | `<data>/shared` | The drop folder on its own. Point two backends at the same one and both serve the same files |
| `CLAUDE_PROJECTS_DIR` | `~/.claude/projects` | Where Claude Code keeps its sessions |
| `DEFAULT_CWD` | your home folder | Directory a chat starts in when neither the app nor the connection picks one |
| `AI_WORKDIR` | `<data>/state/internal_task` | Throwaway cwd for the internal helper actions (titles, quick questions), kept out of your history |
| `DEFAULT_MODEL` | `default` | Model used when the app doesn't override it |
| `DEFAULT_EFFORT` | `xhigh` | Same, for the effort level |
| `DEFAULT_PERMISSION_MODE` | `bypassPermissions` | Same, for the permission mode |
| `PUBLIC_ACCESS_TOKEN` | — | Bearer token for `expose`; generated and saved on first use. Only honoured while an expose mode is active, so a leftover token never locks down a local run |
| `PUBLIC_HOSTNAME` | — | Hostname your proxy serves, for `expose caddy`. `--public-host` on the command line wins over it |
| `PUBLIC_URL` | — | Public address the backend reports in `/api/health`. Set by `cconnect` when it exposes the server, so you rarely write it yourself |
| `SECURITY_KEY` | — | Unlocks the terminal, the files git ignores, committing from the project panel, deleting a pack from the server, an ACP agent's environment variables, the saved database connections and their drivers, Devices, Connections, Claude's tools for the three, YOLO, and Claude reading or editing the server's own `.env`. Generated and saved on first start, then printed on every start; `cconnect key --rotate` replaces it. It is the only gate |
| `BROWSER_EXECUTABLE` | autodetected | Chromium the browser pane drives. Falls back to Chrome, Chromium or Edge, whichever is installed |
| `BROWSER_DEBUG_PORT` | `9333` | Remote debugging port it is launched with |
| `BROWSER_HEADLESS` | `1` | Runs it without a window; set `0` to watch the real browser on the server |
| `BROWSER_QUALITY` | `70` | JPEG quality of the streamed frames. Lower it on a slow link — the pane stays sharp because the resolution does not change |
| `BROWSER_PROFILE_DIR` | `<cache>/browser` | Its own profile, so it never touches the one you browse with |

</details>

## License

MIT — see [LICENSE](https://github.com/jahirxtrap/cconnect/blob/master/LICENSE).
