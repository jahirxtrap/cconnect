# CLAUDE.md — backend

FastAPI server (Python 3.15) between the CConnect apps and Claude Code, ACP agents and the machine,
on the user's PC, VPS or phone. It drives the CLI through `claude-agent-sdk` on the **subscription**:
`core/sdk.ensure_subscription_auth()` drops `ANTHROPIC_API_KEY`, which would otherwise win and bill
API credits.

```
[app] ──WS  /api/chat/ws──> chat router ──> live_sessions ──> claude_runtime ──> SDK query()
      ──REST /api/sessions ─> sessions router ──> services/sessions (~/.claude/projects JSONL)
      ──REST /api/shared ───> shared router ──> the data folder's shared/
      ──REST /api/claude ───> claude router ──> claude_assets (read) + claude_manage (mutate)
```

## Layout

- `core/app.py` — the app (`core.app:app`): router auto-discovery, compression, catch-all 404.
- `core/cli.py` — the `cconnect` command and the supervisor that runs uvicorn as a child; `run.py` is
  the checkout's entry. Always **one worker**: every registry lives in memory.
- `core/` — `paths` (**the** path table; `INSTALLED` picks the data folder), `release`, `config`,
  `db` / `models` / `migrations/`, `settings_defs`, `packages` (**the** one way to change the
  environment), `responses` (**the** envelope `{success, status, message, data}`), `ws` (**the**
  handshake: `accept_authorized`, `opening_message`, `stream_watch`), `failures.Failure` (`reason`
  and `detail`, the base of every service's error), `background.spawn` (fire-and-forget tasks) and
  `process_job` / `process_tree` (children go down with the server).
- `core/packs/` — built-in packs and the pack format (`schema.json`, `builtin.json`). The client
  build and Tauri read them too, as they do `core/scripts/page_*.js`.
- `core/media/formats.json`, `core/archives/formats.json`, `core/files/contents.json` — **the**
  tables of formats and first bytes, built into the app too. A signature has to mean the same in
  Python's `re` and in JavaScript.
- `core/prompts/` — the pieces of the system prompt. User-owned prompts live in
  `data/config/prompts/` and are emptied, never deleted. `{{SHARED_URL}}` becomes
  `cconnect://shared`, never a host: the prompt outlives the address, and the app swaps the scheme.
- `middleware/` — `public_auth`, `security`, `error_handler`.
- `routers/` — thin: validate, call a service, return `api_response()`.
- `services/` — all the logic, one module per integration.
- `mcps/` — the in-process MCP server Claude sees as `cconnect`.
- `schemas/` — the contract with the app.

## Supervisor and updates (`core/cli.py`, `core/packages.py`)

- The supervisor imports none of the server's modules: what needs them runs in a process of its own
  (`python -m core.cli_tools`). Restart and stop reach it through `core/supervisor_door.py`, never by
  polling.
- With `CCONNECT_LIFELINE=1` the server stops when its stdin pipe closes: that is how the desktop app
  stops it (`local_server.rs`), and why it never outlives the app. While it serves, whatever the
  supervisor starts takes `stdin=DEVNULL`: on Windows a child that shares the pipe being read never
  starts. `_end_lifeline` cancels that read before exiting.
- It moves to `paths.WORKING_DIR` before starting anything, so `uv` and `pip` never read the
  configuration of the folder it was launched from. A process that outlives the server (adb, an
  emulator, Tailscale's app) gets `cwd=Path.home()`, or it holds a folder of ours.
- The supervisor updates the install in place and starts the server again: the route and
  `cconnect update` leave `UPGRADE_FLAG` and restart it, and it runs `repo.upgrade_in_place`
  (`uv tool upgrade`). Never `uv tool install --force`, which deletes the environment first. The
  desktop app stops its own server and runs `cconnect update`.
- A release that needs another Python goes through `core/python_switch`, which swaps the environment
  inside its own folder and puts the old one back when it fails.
- Everything that installs goes through `packages.change`, which marks the environment until it
  ends; `_check_install` repairs one left half done before serving. `change_around_programs` moves
  the programs in use out of the way, which Windows lets move but not delete.
- `--detach` over a running server waits for its supervisor to exit before exposing again. What
  Tailscale already serves as asked stays (`_publish`): a name taken down and put back does not
  resolve for minutes.

## Services worth knowing

- Watchers (`chat_list`, `directory_watch`, `project_watch`) run `watchfiles` in their own thread,
  never on the event loop. `project_watch` never recurses: it watches the folders the clients send as
  open, the ones git tracks and each `.git`. `chat_list` merges a chat's live state when it stores a
  scan, never while scanning.
- `chat_turns` — a chat's state (`ChatState`) and the turns it runs, for the chat router and for what
  writes to a chat without an app (`chat_peers`, `chat_delivery`).
- `accounts` / `cli_login` — an account is only its credentials: the CLI runs on the primary config
  with `CLAUDE_SECURESTORAGE_CONFIG_DIR` set to the account folder, and `identity_env` uses that
  folder as the whole config for sign-in and for the models and plan on offer. Sign-in goes through
  the CLI's control requests, never a pseudo-terminal.
- `control_requests.send` is the one way to send the CLI a control request, and `claude_runtime._cli_env`
  the one environment of a conversation's CLI.
- `mcp_remote` — a remote MCP server's sign-in is CConnect's, one for every account.
  `claude_assets.remote_mcp` is the one reading of a remote server's kind, URL and headers.
- `plugin_secrets` — the CLI keeps a plugin's sensitive options per account; `reconcile`, before a
  chat's CLI starts, gives every account the newest ones. It stores fingerprints, never the values.
- `providers.CONTEXT_SCOPES` decides what a provider account's CLI loads: prompt, project files,
  memory, MCP servers and tools. `provider_media` runs its image, video and audio models through the
  standard endpoints only.

## Auth

- `PUBLIC_ACCESS_TOKEN` applies only with `CCONNECT_AUTH_ACTIVE=1`. `PublicAuthMiddleware` gates every
  `/api/*` except its own `_OPEN_PATHS` and the routes that carry their token in the path
  (`TOKEN_PATHS`). WS handshakes check it in `accept_authorized` before accepting.
- `SECURITY_KEY` (`X-Security-Key`, `core/access.key_matches()`) guards what belongs to the machine:
  shells, git-ignored files, git writes, deleting a server pack, an agent's environment, saved
  database connections and their drivers, devices, Connections and turning YOLO on. Each route
  checks it itself, and it only gates while the Bearer gate is on (`gated()`). What a panel needs
  before asking for the key (`repos`, `databases/engines`) stays outside it.
- A turn sent without the key loses the `KEYED_CAPABILITIES`, and the PreToolUse hook keeps Claude off
  `paths.SECRET_ENV_FILES` and the key-gated tools. It reads the paths and commands a tool reaches,
  never the text an edit writes. The capabilities are part of the persistent CLI's `mark`, so
  unlocking mid-chat restarts it.
- A terminal chat's hook routes take what changes the chat only from the CLI's own connection
  (`Terminal.owns_connection`), never from a process it started, which inherits the token.
- `expose tailnet` skips the token. `expose caddy` only advertises: CConnect never touches the proxy.

## HTTP API

- Everything returns `api_response()`. A route that answers with a file uses `FILE_HEADERS`
  (`Cache-Control: no-cache`), or a rewritten file shows its old copy.
- File routes answer the same `attachments.Asked` (`size`, `fit`, `still`, `cover`, `view`, `stream`).
  A rendition's ETag is keyed by its variant, so a change in how one is made needs a new variant name.
- What a file is comes from its name, and from its first bytes (`services/file_kinds`) only when the
  name has no known ending or an `ambiguous` one.
- Uploads stream to disk: a route that takes them by `PUT` goes in `STREAMED_UPLOADS`
  (`middleware/security.py`), outside `MAX_BODY_SIZE`.
- Transcript slices are cursor-based (`before_index`), and while a live session has events to replay
  the tail is cut at `turn_start`, so a turn never arrives twice.
- An archive lists without its password, each entry saying whether it is `locked`, unless its names are
  encrypted too. Reading one answers 423; `archive-unlock` trades the password for a key that stands
  for that file, the only thing URLs carry. 7-Zip gets it on its input, never as an argument.
- `/remote-file` fetches only from public addresses (`is_global`), redirects included, so the server
  never reaches its own machine, LAN or tailnet.
- The server's browser keeps no download: it is streamed once through `/browser/download/<token>`. A
  POST navigation is never asked for again.
- Plugin and MCP icons reach the apps only through the server (`services/asset_icons`), which fetches
  an `https:` one without credentials or redirects.
- Plugin updates are queued in `services/plugin_updates`, one CLI command at a time; its lock also
  serializes the other plugin and marketplace actions. Update all is one batch: the chats reload
  once, at the end, and only if a plugin changed.

## Chat socket (`/api/chat/ws`)

- Every event is typed in `schemas/chat_events.py`. `python -m schemas.contract` writes
  `schemas/chat_events.json`, which the app's `npm run check` turns into types; the release runs it
  with `--check`, and `CCONNECT_CONTRACT_CHECK=1` validates each event as it is sent.
- Events are seq'd per session except the control ones and the mods ones. Re-attaching with `channel`
  + `last_seq` replays only when the outbox covers it (`LiveSession.covers`); otherwise `ready` says
  `stale` and the app reopens from the transcript.
- Account, model, effort, Ultracode and permission mode are the chat's: `ready` carries them, only
  `set_generation` and its siblings change them, and every change goes to all its sockets as
  `generation`.
- `file_change` replaces `tool_use` / `tool_result` for Edit, Write, MultiEdit and NotebookEdit.
  `db_query` / `db_execute` and shared files always arrive whole, whatever `show_tool_use` says.
- The CLI runs the calls of one message in turns: one still behind another carries `waiting`, and
  `tool_started` ends the wait. A `PostToolUse` hook over every tool delays every call, so it is never
  how a call is timed.
- A Code Mode script runs detached and its calls reach the SDK only when it ends: `_Programs` keeps it
  running until its `repl-eval`.
- An `api_error` takes its `severity` and its `resume` from the CLI's error category, in
  `services/api_errors` alone, live and on resume.
- The live `compact_boundary` uses `compact_metadata` with `pre_tokens` / `post_tokens`, not the
  transcript's camelCase.
- The plan windows (`rate_limit`) come only on a CLI's first turn: `usage.live_windows` keeps the last
  ones per account for every socket that attaches.
- **Context size** travels only in `context`, and clients assign it, so `null` clears the ring. It is
  the input and both cache counts of the main conversation, and `post_tokens` on a live boundary. A
  manual `/compact` has no live boundary: the router reads `latest_compact()`.
- An ACP agent's rows come from the agent (`session/load`), outside the seq'd stream; the server
  stores only session ids of agents without `session/list` and the titles the user gives.

## Transcripts and compaction

`services/sessions.get_session_messages` normalizes the JSONL so resume equals live. The CLI's format
is not a contract; what currently holds:

- `_active_entries` walks `parentUuid` (then `logicalParentUuid`) back from the last entry to drop
  rewound branches. Compaction markers survive it (`_is_compact_marker`): the conversation continues
  from `compactMetadata.preservedSegment`, so the summary looks like a dead branch.
- Reading starts at `_last_compact_offset(file)`; `session_segment(..., until=<boundary>)` reads the
  stretch before a boundary only when asked. The CLI rewinds nothing before the last boundary, so
  those points only fork.
- Filter non-conversation entries (`queue-operation`, `attachment`, `custom-title`…) by type, never by
  position. A message from another session is read from its `origin`, never from the text around it.
- `<system-reminder>` blocks are dropped (`_without_reminders`) from compaction summaries and task
  notifications, never from what the user typed.
- A block a tool emits live is rebuilt only when its call answered without an error (`_ran`), so tools
  mark their failures with `reply(..., error=True)`.
- The SDK writes `"entrypoint":"sdk-py"`, which hides a session from `claude --resume`:
  `normalize_session_entrypoint` rewrites it in place after each turn, only over the bytes it wrote.

## Message queue

- The queue is the CLI's. A prompt sent mid-turn is injected into the same turn, and each item is
  rendered **from the transcript** (`_flush_users`), so resume and live agree when the CLI joins
  messages.
- Stop never swallows a message the model has not started answering: `taken` shows its bubble and
  `requeued` takes it away. Messages the CLI joins (`control_requests.JOINED`) travel in one `taken`
  with all their ids.
- What was already shown is decided by identity (`shown_notices`, `uuid`), never by a byte offset.
  `LiveSession.shown_size` is the one mark of how much of the transcript has been shown.
- The turn's own prompt carries a `uuid` the CLI replays before that prompt's `result`; a `result` that
  arrives first belongs to a turn the CLI ran on its own.
- With `quick_reply` on, the CLI's answer to a queued message is kept on its queue item. It gives none
  while a mod screens prompts or on a provider account.
- A `!` command is a prompt holding only `<bash-input>…</bash-input>`, refused at the socket without
  the key. It goes through the same queue and runs when its turn starts, never mid-turn.

## Chats that write to each other

`chat_peers.Mailroom` hooks the CLI's `SendMessage` and `ListAgents`; `chat_delivery` is the way in for
`cconnect send` (`/peers/messages`). Both find chats through `chat_peers.peers`, which holds a locked
project to its own. `peer_links` keeps which chats may always write to which. An answer goes to the
address of its sender (`owner_of`), never to a name.

## Persistent sessions and mods

- With `persistent_sessions` on, `persistent_sessions.pool` keeps one `ClaudeSDKClient` per channel,
  keyed by cwd, account and scope. `session_limit` caps chats holding a process, CLIs and ACP agents
  together, and `registry.trim` releases the least recently used idle ones.
- `session_grace` is one timer, started when the last socket leaves or, if work is running, when it
  ends. Nothing polls it.
- A turn whose `mark` differs only in model, permission mode, effort or Ultracode changes them live
  (`PersistentSession.retune`, inside the bound turn, before `settle()`); effort and Ultracode always
  go together. Any other difference restarts the CLI, which kills its background tasks, so while
  `tasks_alive` it waits for a turn without them. A turn the CLI starts on its own is adopted
  (`own_turn`) and never reshapes the process.
- A chat with a persistent CLI lets it move long calls to the background; a one-shot CLI never does
  (`_background_guard(kept=False)`). A tool that waits for a person answers from `can_use_tool`
  (`Definition.asks`), whose wait does not count.
- `memory_reserve` is read before starting a process and on the system's low-memory signal
  (`services/memory_pressure.py`), never polled.
- Mods use the CLI's internal UI protocol (`services/mods.py`), which moves between versions: every
  request goes through `mods.request`, which returns `None` on failure. The attach says CConnect draws
  `Theme`, what `$.theme.set` sets, and `render` hands those answers over even when the engine marks
  them untouched.
- `control_requests` answers what the SDK rejects as unknown: MCP `elicitation` and the mods' `ui_*`.
- Stopping the server closes the CLIs and agents first, then kills whatever still runs below it. On
  Linux the supervisor is the subreaper of its tree (`adopt_orphans`).

## Local MCP servers on demand (`services/mcp_lazy.py`)

Each stdio MCP server of user, local or plugin scope, and each remote one CConnect holds a sign-in for,
reaches a chat's CLI as an HTTP server under its own name (`/api/mcp/lazy/<token>`). Project servers,
the disabled ones, the other remote ones and any config with an unresolved `${…}` stay with the CLI.

- `initialize` and every list come from `mcp_catalogs`, so the CLI starts with no server process; the
  real one starts on the first call (`_Link`). Every start rereads the lists.
- The catalog's key keeps a plugin's `${user_config.*}` as placeholders: accounts hold their own values
  and a server name keeps a single catalog.
- One stateful `StreamableHTTPSessionManager` per server and CLI, with `json_response=False` (JSON
  drops progress, logs and forms) and `session_idle_timeout=None`. A newer `mcp-protocol-version` gets
  the 400 an older server gives.
- A CLI's servers go in a private file (`state/mcp-configs`), never in its arguments, which every user
  can read.

## Database (`data/config/cconnect.db`)

Every record the server keeps lives in SQLite (WAL), never in a loose JSON file. Files are only for
prompts, packs, account folders, caches, logs and process files.

- **The migrations are the schema** (`core/migrations/versions/`), each with a working `downgrade()`,
  run to `head` on every start. Scaffold with `alembic revision -m "<what>"` and write it by hand;
  `create_all` is never called and `core/models.py` mirrors the result.
- One migration per release: until it is out, edit it. `schema_migrations` stores each one's SHA-256,
  and a released migration is immutable.
- Every table and column carries an English comment, in the migration and in the model.
- Timestamps are UTC ISO 8601 text (`Timestamp`).

## Settings and visibility

- Model, effort, permission mode, streaming, CLI source and block visibility are backend-owned. Every
  write ends in `settings_store.announce`, which pushes the whole `settings_changed` payload.
- `show_thinking` / `show_tool_use` / `show_file_change` / `show_compact` take `full | label | off`,
  applied the same live and on resume. Simple mode never hides file changes, shared files, query
  blocks, forms or the `task_*` / `agent_result` events Running needs.
- A turn always produces the full detail and `visibility.shrink` alone cuts it for each socket: what
  generates events never reads a visibility setting. `LiveSession.turn_start` is a place in the
  transcript, not a row count.

## MCP server (`mcps/`)

- Each tool is a module-level `Definition` named in capitals (`DB_QUERY`). `make_tools(context)` runs
  every turn and binds it to its handler; `[]` removes the module's tools from that turn. Every text
  answer goes through `reply`. A module whose tools reach key-gated things declares
  `needs_key(name, args)`.
- Tools are **deferred behind tool search**, except those marked `eager`. `guide` puts the first
  paragraph of the description in the system prompt (`TOOLS.md`), which is what makes Claude reach for
  it. Every tool can be turned off in Settings → Tools unless it is `configurable=False`.
- `ask_component` lives in `mcps/components.py`: every value is a string, an `id` means the element
  carries a value, labels travel as keys, `show_if` also drops the value, validation is client-side.
  `mcps/media.py` is the one table of what renders inline.
- **Adding an element**: `TYPES` + `FIELDS` and its line in `DESCRIPTION`; `ComponentElement` in
  `client/.../data/chatModels.ts` and `toElement` in `.../services/chatSocket.ts`; the `{#if}` chain in
  `ComponentElements.svelte`; the `summary` in `ComponentBlock.svelte`, which must keep `secret` values
  out of the chat, and its validation; `en.json` and the other catalogs.

## Databases

`core/databases/engines.json` is the engine catalog, with `defaults` and `extends` for the families.
Connections are `file`, `server` or `url` (`custom`, which borrows its backend's rules through
`spec_of`). Every data call takes a `Scope` (connection and database), one engine per scope.

- A driver install pins every requirement of `cconnect` at its installed version, so it never moves the
  server's packages. `uv tool upgrade` prunes the drivers, so an update installs them again
  (`kept_packages`).
- Nothing in `database_data` trusts the client. Reads and writes are told apart by sqlglot, failing
  closed; anything that is not a read takes the key. A read runs in a transaction that is rolled back.
- A `schema` in the scope holds for that call only: the pool never hands it on.
- A statement no transaction admits (`OUTSIDE_TRANSACTION`) runs in autocommit after `release_others`.
- The WHERE filter must be one reading statement, with colons escaped and closed on a newline.
- Every query has a deadline: the engine's statement timeout, or a timer that cancels it.
- Optional reflection runs in its own session (`_probe`): a failed statement aborts the rest of the
  transaction in PostgreSQL and DuckDB. Tables are rebuilt from columns and primary key, never
  autoloaded.
- Claude's tools answer in text (`mcps/databases.render`), read back by `statements_of`: the two change
  together.
- A SQL export is a dump built from the catalog (`export_dump`), never `pg_dump`.

## Devices

- `core/devices/tools.json` pins the tools by URL, size and SHA-256. `services/device_tools` finds adb
  on the PATH, in the SDK or in `paths.ANDROID_TOOLS_DIR`, where `install()` downloads what is missing.
- `services/adb` speaks adb's host protocol on its socket. A host service may answer `OKAY` and still
  reply `FAIL`, which `Connection.string` raises.
- `services/devices.hub` is **the** state: adb's push stream and `services/discovery`, which browses the
  Wi-Fi debugging services itself with zeroconf, so nothing polls. A device is known by its hardware
  serial (`ro.serialno`), the same over USB and Wi-Fi, and an address that answers with another serial
  is refused.
- Emulators come from the AVD folder, never from a process, and start detached from the server.
- `services/device_screen` turns scrcpy's stream into the browser pane's frame wire (`services/frames`).
  One session per device, shared by its viewers.
- Every route and tool takes the key. A turn with the capability gets the panel's adb first on its
  CLI's PATH, through a relay that claims the device for the chat (`services/adb_relay`).
- A device's files (`services/device_storage`) are streamed with no copy on the server. Moves and copies
  follow `services/file_tree`, the one rule Shared also follows.

## Connections

`services/connections.hub` is the state of the panel, behind the key.

- `services/ssh` pins the host's key the first time and answers `host_key` when it changes.
- A VPN is a wireproxy process: the system's routes never change, and a host that goes through one dials
  its loopback SOCKS5 proxy.
- Claude reaches only what the person allows: `mcps/connections._guarded` refuses a host that would
  reuse the key or the address of one it may not use, and moving a host asks for its password again.
- `services/ssh_copy` reads both sides whole before it writes, so a clash leaves everything as it was.

## Configuration

Environment variables, declared in `core/config.py` and `core/paths.py`; the table lives in the root
`README.md`. A checkout's `backend/.env` is loaded before any path is computed. What the server
generates (the security key, the access token) lives in the data folder's `config/.env`.

## Conventions

1. **Routers stay thin**; logic lives in `services/`, new integrations get their own module.
2. **No comments.** A one-line descriptive docstring only when a constraint cannot be expressed in code.
3. **Imports at the top**; a heavy one is `lazy import` / `lazy from`, never an import inside a function.
4. **Subprocesses that print text use `encoding="utf-8", errors="replace"`** (Windows is cp1252).
5. **Nothing polls** what can announce itself, and a cache is keyed by what changes it, never by time.
6. **Auto-reload only in a checkout on Linux/macOS.** On Windows it breaks the CLI subprocess, so restart
   by hand.
