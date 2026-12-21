# CLAUDE.md — backend

FastAPI server between the CConnect apps and Claude Code, ACP agents and the machine, on the
user's PC, VPS or phone. It drives the CLI through `claude-agent-sdk` on the **subscription**:
`core/sdk.ensure_subscription_auth()` drops `ANTHROPIC_API_KEY`, which would otherwise win and bill
API credits. With `sdk_auto_update` the SDK upgrades itself once the server is up, after the first
read of the CLI's info (`cli_info.refresh`), so a bundled CLI is never replaced while it runs; the new
version loads at the next start, and stopping waits for the install to end (`update_settled`).
Neither holds the port: a request that needs the CLI's info waits on that same first read.

```
[app] ──WS  /api/chat/ws──> chat router ──> live_sessions ──> claude_runtime ──> SDK query()
      ──REST /api/sessions ─> sessions router ──> services/sessions (~/.claude/projects JSONL)
      ──REST /api/shared ───> shared router ──> backend/data/shared/
      ──REST /api/claude ───> claude router ──> claude_assets (read) + claude_manage (mutate)
```

## Layout

- `core/app.py` — the app (`core.app:app`): router auto-discovery, compression, catch-all 404.
  `middleware/compression` answers in zstd, or in gzip to a client that does not take zstd, by
  `Accept-Encoding`; it builds on Starlette's `IdentityResponder`, so ranges, media and streams behave alike.
- `core/cli.py` — the `cconnect` command and the supervisor that runs uvicorn as a child.
  `run.py` is the checkout's entry. Always **one worker**: every registry lives in memory. With
  `CCONNECT_LIFELINE=1` the server stops when its stdin pipe closes, so it never outlives the
  desktop app; uvicorn gets `stdin=DEVNULL`, or Windows deadlocks on the inherited pipe.
  The runtime record names the supervisor (`SUPERVISOR`). `--detach` over a running server stops
  it with the stop flag and waits for that supervisor to exit, whose `atexit` drops the funnel,
  before exposing again; it reports success once the recorded server itself listens on the port.
  The supervisor stays light: it imports none of the server's modules, and `doctor`, `clients`,
  `update` and the update step run in a process of their own (`python -m core.cli_tools`). Restart
  and stop reach it through `core/supervisor_door.py`: `knock(flag)` leaves the flag and wakes it
  over a local connection whose address and key live in `state/.supervisor`, so nothing polls.
  `/system/restart` and `/system/stop` knock before they exit, since in a checkout on Linux and
  macOS uvicorn's reloader outlives its worker.
  On Windows the supervisor updates the install itself and starts the server again where it runs
  (terminal, `--detach` or the desktop app): the route and `cconnect update` leave `UPGRADE_FLAG`
  with its pid and restart the server, and the supervisor runs `repo.upgrade_in_place` in a
  `core.cli_tools` process. That is
  `uv tool upgrade`, which follows the receipt and so never rebuilds an environment in use (a
  `--with` set that differs from the receipt does, and fails), then puts back the database drivers
  it pruned; its only failure is copying the launcher in use, which needs no update. The desktop
  app updates its own server by stopping it and running the command `cconnect update --plan`
  prints, with `--force` so uv never removes an environment whose launcher it could not delete.
  A lifeline server cancels its watcher's pipe read
  before it exits (`_end_lifeline`), or Windows ends the interpreter with an access violation.
- `core/` — `paths` (**the** path table; `INSTALLED` picks the data folder), `release`,
  `config`, `db` / `models` / `migrations/`, `settings_defs` / `settings_store`, `responses`
  (**the** envelope `{success, status, message, data}`), `ws` (**the** handshake:
  `accept_authorized`, `opening_message`, `stream_watch`), `process_job` (Windows job object
  that takes child processes down with the server).
- `core/packs/` — built-in packs and the pack format (`schema.json`, `builtin.json`); the client
  build and Tauri read them too, as they do `core/scripts/page_icon.js`.
- `core/prompts/` — the system prompt pieces (`CCONNECT.md`, `BLOCKS.md`, `BROWSER.md`,
  `INSTALL.md`, `MODS.md`, `SUGGESTIONS.md`, `TOOLS.md`). User-owned prompts (`USER.md`, per
  project) live in `data/config/prompts/` and are emptied, never deleted. `{{SHARED_URL}}`
  becomes `cconnect://shared`, never a host: the prompt is fixed when the CLI session starts,
  and the app swaps the scheme for the server it talks to (`shared_scheme` in health).
- `middleware/` — `public_auth`, `security`, `error_handler`.
- `routers/` — thin: validate, call a service, return `api_response()`.
- `services/` — all the logic, one module per integration. Watchers (`chat_list`,
  `directory_watch`, `project_watch`) run `watchfiles` in their own thread, never on the event
  loop. `chat_list` merges a chat's live state (`activity`, `resident`) under its lock when it
  stores a scan, never while scanning. `project_watch` never recurses (on Linux that is an
  inotify watch per folder): it watches the folders the clients send as open, the ones git tracks
  and each `.git`.
- `services/accounts` / `cli_login` — an account is only its credentials: the CLI runs on the
  primary config with `CLAUDE_SECURESTORAGE_CONFIG_DIR` set to the account folder. Sign-in and the
  models, plan and fast mode CConnect offers use `identity_env` (the account folder as the whole
  config). Every CLI a Claude account starts is told the id that lineup resolves its choice to
  (`claude_runtime._cli_model`, `cli_info.exact_model`), since the primary config resolves an alias
  as whichever account wrote it last; in plan mode the alias goes as chosen, as the CLI may plan with
  another model. Account sign-in goes through the CLI's control requests (`claude_authenticate`), never
  a pseudo-terminal. `login_expiry` caches per `.credentials.json`.
- `services/mcp_remote` — a remote MCP server's sign-in is CConnect's, one for every account: the
  client it registered and the tokens live in `mcp_sign_ins`, and one `OAuthClientProvider` per URL
  refreshes them for every CLI. The SDK loads stored tokens without their expiry, so the store keeps
  the epoch second and hands back `expires_in` rounded down. A sign-in runs on its own provider
  that sees no tokens, so cancelling or failing keeps the held one; it comes back to
  `/api/mcp/sign-in/callback` (a browser on the server's machine) or as a pasted URL, matched by
  `state`. A server answering 401 later clears the sign-in. `claude_assets.remote_mcp` is the one
  reading of a remote server's kind, URL and headers.
- `services/plugin_secrets` — the CLI keeps a plugin's sensitive options in the secure storage,
  so each account would hold its own. `reconcile` (before a chat's CLI starts) gives every account
  what another holds, through each account's `claude plugin configure`; a fingerprint per storage
  and plugin (`plugin_secret_marks`, never the values) tells which account changed one, the newest
  winning, and a plugin not installed is skipped. Saving options from the app (`share`) writes
  the secret ones to every account, also where they live in the macOS keychain, which `reconcile`
  cannot read. Account logins stay per account; claude.ai connectors too.
- Every conversation CLI gets its environment from `claude_runtime._cli_env`; a provider model
  without a known window gets `CLAUDE_CODE_DISABLE_1M_CONTEXT=1`.
- A provider account's starting context is one of `providers.CONTEXT_SCOPES`, which decides what
  its CLI loads: the preset prompt, project files and memory, MCP servers (`servers`), CConnect's
  own tools (`cconnect`, with their guides), the built-in tools (`tools`), tool search and which
  tools are denied. Reduced keeps the file tools and Bash, every MCP server deferred and CConnect's
  tools without their guides, all deferred but `share_files` and `history` (`_LEAN_TOOLS`).
  Standard and Reduced deny `ORCHESTRATION_TOOLS`, which only Complete keeps.
- `services/provider_media` lists the models of a provider account that make images, videos and
  audio, each kind from the first listing that declares any, with the options each one lists, and
  makes them: images through `images` or `images/generations`, videos only through the standard
  asynchronous `videos` API (submit, poll the job on the same server, download its `content`),
  speech and music through `audio/speech`. A video or speech catalog (`videos/models`,
  `audio/speech/models`) declares each model's parameters; CConnect offers only the ones it knows
  how to choose (`_CHOICES`), so nothing else reaches the provider. The cost shown is the one the
  provider reports (`usage.cost`); list prices are read only for images, the one shape they share.
  `services/media_chats` runs a media chat's turn: the choice goes in the transcript as a
  `cconnect-media-chat` entry, what it made as a `cconnectMedia` row, and the files land in the
  project's `generations/images`, `videos` or `audio`.
- `mcps/` — the in-process MCP server Claude sees as `cconnect`.

## Auth

- `PUBLIC_ACCESS_TOKEN` applies only with `CCONNECT_AUTH_ACTIVE=1`. `PublicAuthMiddleware` gates
  every `/api/*` except `/api/health` and the loopback routes that carry their own token
  (`/api/agents/browse`, `/api/mcp/agent/<token>`, `/api/mcp/lazy/<token>`, `/api/pages/<id>/…`,
  since an iframe cannot send headers, and `/api/terminal/hook/<token>`), plus
  `/api/mcp/sign-in/callback`, which only completes a sign-in already waiting for its `state`. WS
  handshakes check it in `accept_authorized` before accepting.
- A terminal chat's hook routes take what changes the chat (account, YOLO, the toolbar it reports,
  the quick chat) only from the CLI's own connection (`Terminal.owns_connection`), never from a
  process it started, which inherits the token.
- `SECURITY_KEY` (`X-Security-Key`, `core/access.key_matches()`) guards what belongs to the machine:
  shells, git-ignored files, git writes, deleting a server pack, an agent's environment, saved
  database connections and their drivers, devices, Connections and turning YOLO on. Each route
  checks it itself, and it only gates while the Bearer gate is on (`gated()`). Reads the panels need
  before asking (`repos`, `databases/engines`) stay outside it. `GET /system/key` answers 200 only
  with the key; the app checks a key with it before saving it.
- A turn sent without the key loses the `KEYED_CAPABILITIES`
  (`core/access.authorize`, per `prompt`), and the PreToolUse hook keeps Claude off
  `paths.SECRET_ENV_FILES` and the key-gated tools. It reads the paths and commands a tool
  reaches, never the text an edit writes. The capabilities are part of the persistent CLI's
  `mark`, so unlocking mid-chat restarts it.
- `--expose tailnet` skips the token. `--expose caddy` only advertises, so `--stop` never closes
  a Funnel it did not open (`.detached.provider`).

## HTTP API

Everything returns `api_response()`; routers are auto-discovered from `routers/`. A route that
answers with a file uses `FILE_HEADERS` (`Cache-Control: no-cache`), or a rewritten file shows
its old copy.

The shared and project file routes share their renditions: `attachments.rendering` decides what
`?size=` and `?fit=` make (image, `still` of a video, `cover` of an audio file) and
`responses.rendition_response` answers it with an ETag keyed by that variant, so a change in how one
is made needs a new variant name. `services/file_info.describe` reads a file's own metadata
(Pillow, PyAV, pypdf); PyAV also opens text and images, so media counts only with an audio stream or
a video stream with a duration. Transcript slices are cursor-based (`before_index`), and while a live session has
events to replay the tail is cut at `turn_start` so a turn never arrives twice. Uploads
stream to disk, so `PUT` is outside `MAX_BODY_SIZE`.

Each project's `temp` folder (`services/temp`) deletes its items when their time comes; a folder
inside it is one item, deleted whole, so nothing inside has a time of its own. The `/shared/ws`
snapshot carries `temp_item`, the item a listed folder lies in, and a time that changes with no
file changing (`set_expiry`, a renewal, a sweep) reaches the viewers through `temp.follow` and
`DirectoryWatchHub.refresh`.

`/remote-file` (`services/remote_files`, capability `remote_files`) reads a file on the web for a
web page that may not read it itself (CORS). Every hop, redirects included, is fetched from an
address its name resolves to only if all of them are public (`is_global`), pinned with `Host` and
`sni_hostname`; anything else answers a 307 to the URL, so the browser fetches it from its own
network and the server never reaches its own machine, LAN or tailnet. The answer is served as an
attachment under `Content-Security-Policy: sandbox`.

The browser never saves a file on the server: Chromium's downloads are denied
(`Browser.setDownloadBehavior`), loaded again with the page's cookies
(`Network.loadNetworkResource`) and streamed once through `/browser/download/<token>`, announced
only to the socket that last drove the page (`drove`), so two viewers never both download.
A `blob:` is read in the frame that made it (`page_blobs.js` keeps its `Blob`, else a fetch in an
isolated world) through `IO.resolveBlob`: each frame's main context is tracked (`_contexts`), and
cross-site frames, which run in their own target, are auto-attached and get the same script
(`_attach_frame`; `Page.enable` first, or the script never runs). A `data:` is decoded. A POST
navigation is never asked for again: `Fetch` pauses every document response, and one that is a
file (`_saved_as_file`) is taken as a stream and failed once read, so the page stays. The pauses
and the frames waiting to start have their own queue (`_Cdp.waiting`), since an ordered handler
waiting on that page would never answer them. A token
nobody claims within a minute is released. `/browser/fetch` streams a link or image the same
way. Both answer under `CONTAINED_HEADERS`.

A plugin's icon (`icon` in its `plugin.json`, inside the plugin) and an MCP server's (`icons` in
the `serverInfo` its stored catalog holds, else its plugin's) reach the apps only through
`/claude/plugins/icon` and `/claude/mcp/icon` (`services/asset_icons`). An SVG goes as it is, any
other image is decoded and encoded again, and an `https:` icon is fetched by the server, without
credentials or redirects; the apps never fetch an icon's own URL.

A relative-path plugin of a marketplace added from a local path is read where the CLI loads it, in
place (`_in_place`), not from its copy in `cache/`. A plugin's MCP servers are read in the CLI's order: its `.mcp.json`, then each `mcpServers` shape
(a JSON file, an inline map, a `.mcpb`/`.dxt` bundle named by its own manifest, or a list of them).
A bundle's config keeps `${__dirname}`, so it stays with the CLI. `listed_plugins` asks
`claude plugin list --json` which plugins the CLI refuses for their `engines["claude-code"]` range,
and only when one declares it. A plugin's `latest` is its marketplace catalog's version when it differs
from the installed one, read from the local copy, so it moves only when that marketplace is updated.

A plugin update is queued in `services/plugin_updates` and runs one CLI command at a time; its lock
also serializes the other plugin and marketplace actions, which write the same files. The update
runs with `--json`, and one the CLI reports as `up_to_date` reloads no chat. Each plugin's
state (`queued`, `updating`, `failed` with the CLI's message) travels in `/claude/plugins` and as
`plugin_updates` on the list socket, with `finished` naming the ones just done and whether a reload
was held. Update all (`/claude/plugins/update-all`, and `extension_manage` updating plugins without names,
which waits for the batch) queues every installed plugin but the local ones as one batch, since
`claude plugin update` refreshes its own marketplace first: the chats reload once, when the batch
ends and only if one changed, and one `finished` names them all with `ok` and `changed`. The
marketplaces' Update all (`/claude/marketplaces/update-all`) refreshes every catalog in one command.

## Chat socket (`/api/chat/ws`)

- Every event is typed in `schemas/chat_events.py`. `python -m schemas.contract` writes
  `schemas/chat_events.json`, which the app's `npm run check` turns into types; the release runs
  it with `--check`, and `CCONNECT_CONTRACT_CHECK=1` validates each event as it is sent.
- Events are seq'd per session except the control ones (`ready`, `permission_mode`,
  `history_chunk`, `usage`, `session_info`, `ask_*`, `activity`) and the mods ones.
  `mod_toast` / `mod_invalidate` / `mod_focus` / `mod_scroll` / `mod_request` are never replayed,
  and every `mod_render` gets a `mod_tree`, null when no CLI is attached.
- Re-attaching with `channel` + `last_seq` replays only when the outbox covers it
  (`LiveSession.covers`); otherwise `ready` says `stale` and the app reopens from the transcript.
  Re-attaching never changes the chat's account (`ready` carries it, only `set_generation`
  changes it). Model, effort, Ultracode and permission mode are the chat's: `ready` carries
  them and every change goes to all its sockets as `generation`.
- `file_change` replaces `tool_use` / `tool_result` for Edit, Write, MultiEdit and NotebookEdit.
  `db_query` / `db_execute` carry `query` and `statements` (`mcps/databases.statements_of`) and,
  like shared files, always arrive whole whatever `show_tool_use` says.
- The CLI runs the calls of one message in turns. The `PreToolUse` hook fires when a call's turn
  comes: a `tool_use` / `agent` still behind another carries `waiting`, and `tool_started` ends the
  wait. Its `ms` runs from that start, or from the moment the person allows the call, to its result
  (`tool_calls.finish`), as `sessions._tool_durations` derives it from the transcript's timestamps.
  No `PostToolUse` hook is registered for it: one delays every call.
- A Code Mode script runs detached: `REPL` answers `(dispatched #N)` and its calls reach the SDK only
  when it ends, without the `ranByToolUseId` the transcript gives them. `_Programs` opens each
  script as `program-<REPL id>` (the same id on resume) when the transcript writes the call, keeps it
  running until that eval's `repl-eval` (`settled`, `late`, `lost`) and holds its calls until the
  transcript names their script (`sessions.scripts_written`). A step it waits on (`task_started` with
  `is_backgrounded: false`) is no background task unless it moves there or outlives the turn.
- An `api_error` takes its `severity` and its `resume` (`continue` or `retry`) from the CLI's error
  category, in `services/api_errors` alone, live and on resume. The app offers that action, and
  Continue after `interrupted`, only on the last row of an idle chat.
- The live `compact_boundary` uses `compact_metadata` with `pre_tokens` / `post_tokens`, not the
  transcript's camelCase, and `compact` carries `earlier` for `load_history(until=…)`.
- The plan windows (`rate_limit`) come only on a CLI's first turn, so `usage.live_windows` keeps
  the last ones per account and sends them to every socket that attaches.
- An ACP agent's chat (a `start` that names one) gets `agent_state` and `history` outside the
  seq'd stream. Its rows come from the agent (`session/load`); the server stores only session ids
  of agents without `session/list` and the titles the user gives.
- **Context size** travels only in `context`, and clients assign it, so `null` clears the ring.
  It is `input_tokens + cache_read + cache_creation` from each `AssistantMessage.usage` and from
  the main conversation's `message_delta` (a provider can send `0` in `message_start`), and
  `post_tokens` on a live boundary. A manual `/compact` has no live boundary, so the router reads
  `latest_compact()` after the turn; a closed session reads `sessions.context_tokens_in`.

## Transcripts and compaction

`services/sessions.get_session_messages` normalizes the JSONL so resume equals live. The CLI's
format is not a contract; what currently holds:

- `_active_entries` walks `parentUuid` (then `logicalParentUuid`) back from the last entry to
  drop rewound branches, only when some node has two or more children.
- Compaction markers survive that walk (`_is_compact_marker`): the summary hangs off the boundary
  while the conversation continues from `compactMetadata.preservedSegment`, so it looks like a
  dead branch.
- Reading starts at `_last_compact_offset(file)`. `session_segment(..., until=<boundary>)` reads
  the stretch before a boundary, only when the user asks for earlier messages, and
  `list_checkpoints(..., until=…)` answers `{points, earlier}`. The CLI rewinds nothing before
  the last boundary, so those points only fork.
- Filter non-conversation entries (`queue-operation`, `attachment`, `file-history-snapshot`,
  `custom-title`, `mode`, `last-prompt`…) by type, never by position.
- A message from another Claude session is a meta `user` entry with `origin.kind: "peer"`; it is
  read from `origin` (`name`, `body`) live and on resume, never from the text around it.
- `<system-reminder>` blocks are for the model: `_without_reminders` drops them from compaction
  summaries and from what is left around a task notification, never from what the user typed.
- A block a tool emits live when it runs (shared files, a pack export) is rebuilt
  only when its call answered without an error (`_ran`), so a call a hook refused shows nothing on
  resume either. Tools mark their failures with `reply(..., error=True)`.
- The SDK writes `"entrypoint":"sdk-py"`, which hides a session from `claude --resume`. Each turn
  rewrites it to a space-padded `"cli"` in place, only over the bytes it wrote, in a worker thread.

## Message queue

A prompt sent mid-turn is injected into the same turn: `run_prompt` runs the SDK in
streaming-input mode and drains the queue, rendering each item **from the transcript**
(`_flush_users`), so resume and live agree when the CLI joins messages. A task notification is
written twice, so `LiveSession.shown_notices` keeps what the tail already sent and
`_flush_users` skips it; a byte offset is not enough. `_flush_users` also runs when the CLI writes
the transcript, so a message shows the moment the CLI takes it.

Each queued message goes out with `requeue_if_interrupted_within_ms`: a Stop that crosses with the
turn taking it in makes the CLI put it back in its queue under the same uuid, so Stop
never swallows a message the model has not started answering. The CLI's `started` for a queued
message sends `taken` (its bubble, before the transcript holds the row) and drops it from the queue
snapshot; a second `queued` for it is a put-back and sends `requeued`, which takes the bubble away.

With `quick_reply` on, queued messages carry `quick_reply: true` and the CLI's `system/quick_reply`
is kept on the queue item (`LiveSession.quick_replies`). The CLI gives none while a mod screens
prompts (`prompts_screened_v1` in `system/init`) or on a provider account (it declares the same
capabilities there, so the account decides), and then messages stay in the queue's chips.

The turn's own prompt is handed over with a `uuid` like the drained ones, and the CLI replays it
(`replay-user-messages`) before that prompt's `result`, slash commands included. A `result`
that arrives before the replay belongs to a turn the CLI ran first on its own (a new CLI's
"didn't finish before the previous session ended" notice), so the turn goes on; ending there
left the prompt to arrive as a `tail` and the sender saw it twice.

A `!` command is a prompt holding only `<bash-input>…</bash-input>` (`shell_commands.pending_command`),
refused at the socket without the key. It goes through the same queue and runs when its turn
starts (`LiveSession.run_shell`, events `shell_output` / `shell_exit`), and the CLI gets the
composed prompt. `drain` never hands one over mid-turn: it puts it back at the head and lets the
turn end once the CLI is settled, so what follows keeps its order. The shell folder a `cd` leaves
lives in the `LiveSession`.

## Persistent sessions and mods

- With `persistent_sessions` on, `persistent_sessions.pool` keeps one `ClaudeSDKClient` per
  channel, keyed by cwd, account and scope. `session_limit` caps chats holding a process (CLIs
  and ACP agents together) and `registry.trim` releases the least recently used idle ones.
- The grace (`session_grace`) is one timer, started when the last socket leaves or, if work is
  running, when it ends (`_schedule_cooldown`); nothing polls it.
- A turn whose `mark` differs only in model, permission mode, effort or Ultracode changes them
  live (`PersistentSession.retune`, inside the bound turn); effort and Ultracode always go
  together through `apply_flag_settings`, since an effort alone turns Ultracode off. Any other
  difference (YOLO, mods, capabilities, scope…) or another account restarts the CLI. A change
  sent mid-turn (`set_model`, `set_permission_mode`, `set_effort`) updates the resident's mark
  too, so the next turn does not repeat it. A turn the CLI starts on its own is adopted (`own_turn`)
  with `resident(keep=True)` and never reshapes the process.
- A restart kills the CLI's background tasks, so while `LiveSession.tasks_alive` a differing
  `mark` does not restart: what can change live does (`PersistentSession.retune`)
  and the rest waits for a turn without tasks. `retune` runs inside the bound turn, before
  `settle()`: the CLI answers `set_model` with a user line of its own, which an unbound pump
  takes for a turn of the CLI's and waits out.
- `memory_reserve` is read only before starting a process and on the system's low-memory signal
  (`services/memory_pressure.py`), never polled. Below it, `registry.relieve` stops idle MCP
  servers, then releases idle chats, oldest first. A one-shot CLI always gets the no-background
  environment (`_background_guard(kept=False)`).
- Mods use the CLI's internal UI protocol (`services/mods.py`), which moves between versions:
  every request goes through `mods.request`, which returns `None` on failure. `forget_plugin`
  drops a disabled plugin's surface once its turn ends. The attach says CConnect draws `Theme`,
  what `$.theme.set` sets: a `ui_render` of `Theme` under `theme` is answered by the engine
  itself with the look's `colors`, `overrideColorScheme` and a still `backdrop` (an image is
  pulled by pieces under `image:<id>:<n>`), under `backdrop` by the mod's own hook with the
  scene's `Svg` and its `glass`. The engine never marks those answers rewritten, so `render`
  hands their props over anyway, and the site has no viewport of its own (`render_in_chat`).
- `control_requests` answers what the SDK rejects as unknown: MCP `elicitation` (turned into the
  chat's form by `elicitation`) and the mods' `ui_*`. `serve` wraps a persistent CLI's query and
  `Answering` a one-shot's transport.
- Stopping the server closes the CLIs and agents first (`live_sessions.close_processes`), then
  kills whatever still runs below it (`process_tree.terminate_descendants`): a CLI busy with a
  background task outlived a restart and kept the port. On Linux the supervisor is the subreaper of its tree
  (`adopt_orphans`), so what escaped with `setsid` or `nohup`, or survived a crash of the server,
  comes back to it and dies when the server ends; `reap_adopted` collects the ones that exit first.

## Local MCP servers on demand (`services/mcp_lazy.py`)

Each stdio MCP server of user, local or plugin scope reaches a chat's CLI as
`{"type": "http", "url": ".../api/mcp/lazy/<token>"}` under its own name, and so does a remote one
CConnect holds a sign-in for (`mcp_remote.held_urls`), reached with that sign-in, so the CLI of any
account needs none. Project servers, the disabled ones, remote ones without CConnect's sign-in and
any config with an unresolved `${…}` stay with the CLI. A plugin's
`${user_config.*}` is filled the way the CLI fills it (`claude_assets.option_values`): its
`pluginConfigs` options in `settings.json`, its `pluginSecrets` in the secure storage's
`.credentials.json` (on macOS they live in the keychain, so those servers stay with the CLI), the
manifest's default, and an empty string for an optional field.

- `initialize` and every list come from `mcp_catalogs` (keyed by command, arguments and
  environment), so the CLI starts with no server process. A server with no catalog starts as
  before while one is read in the background. The key keeps a plugin's `${user_config.*}` as
  placeholders: accounts hold their own option values, and storing a catalog drops the other
  keys of that server name, so per-account keys evicted each other on every chat.
- The real process starts on the first call (`_Link`) with the environment the CLI would give
  it. Every start rereads the lists and sends `list_changed` when they changed.
- The first start per backend run goes through the launcher (`uvx`, `npx`); later ones run the
  process it spawned directly (`CCONNECT_MCP_SPAWN` marker), falling back to the launcher. Every
  start carries the marker, and Processes shows a marked tree as one part, like the CLI's own MCPs.
- The proxy speaks the handshake era: it answers a newer `mcp-protocol-version` with the 400 an
  older server gives.
- mcp 2.4: one stateful `StreamableHTTPSessionManager` per server and CLI, `json_response=False`
  (JSON drops progress, logs and forms) and `session_idle_timeout=None`. `_Proxy` overrides
  `get_capabilities`. `stdio_client` needs the whole environment passed.
- A persistent CLI's servers close with it, a one-shot's at the end of the turn, and
  `release_idle` stops unused ones when memory runs short.
- A CLI that reads no user settings (the Reduced scope) is also handed the other servers of user,
  local or plugin scope by their config, a plugin's `${CLAUDE_PLUGIN_ROOT}` and `${user_config.*}`
  already filled. Every server a CLI gets goes in a private file under `state/mcp-configs`, passed
  with `--mcp-config` and deleted with the CLI, never in its arguments, which every user can
  read. When those servers change (a plugin turned on or off, a remote sign-in held or dropped),
  `LazyServers.outdated` marks the persistent CLI to restart on its next turn. A sign-in's
  `/login/wait` reads the server's catalog (`mcp_lazy.prepare`), so the restart serves it.

## Database (`data/config/cconnect.db`)

Every record the server keeps lives in SQLite (WAL), never in a loose JSON file. Files are only
for prompts, packs, account folders, caches, logs and process files.

- **The migrations are the schema** (`core/migrations/versions/`), each with a working
  `downgrade()`, run to `head` on every start. Scaffold with `alembic revision -m "<what>"` and
  write it by hand; `create_all` is never called and `core/models.py` mirrors the result.
- `schema_migrations` stores each migration's SHA-256. A released migration is immutable.
- Every table and column carries an English comment, in the migration and in the model.
- Timestamps are UTC ISO 8601 text (`Timestamp`); the API answers epoch seconds where it did.
- Triggers (all of them): `session_todos_touched` stamps `session_todos.updated_at`.

## Settings and visibility

Model, effort, permission mode, streaming, CLI source and block visibility are backend-owned, in
the `settings` table. `show_thinking` / `show_tool_use` / `show_file_change` / `show_compact` take
`full | label | off`, applied the same live and on resume; `label` never strips an agent's
subtasks. Simple mode never hides file changes, shared files, query blocks, forms or the
`task_*` / `agent_result` events Running needs. Every write (`settings_store.set` / `reset`,
`cli_settings.set` / `reset`) ends in `settings_store.announce`, which pushes the whole
`settings_changed` payload on the list socket, so no client keeps a stale copy.

A turn always produces the full detail, kept in the outbox for whoever attaches later, and
`visibility.shrink` alone cuts it for each socket as it is sent: what generates events never reads
a visibility setting. `LiveSession.turn_start` is a place in the transcript, not a row count, and
`sessions.committed_index` counts the rows before it as each client sees them.

## MCP server (`mcps/`)

- Each tool is a module-level `Definition` (`mcps/definition.py`) named in capitals
  (`DB_QUERY`). `make_tools(context)` runs every turn and binds it to its handler; returning
  `[]` removes the module's tools from that turn. A turn-dependent description is a `replace`,
  and every text answer goes through `reply`. A module whose tools reach key-gated things
  declares `needs_key(name, args)`.
- Families behind a setting are left out while it is off, key-gated ones need the key, and the
  rest are **deferred behind tool search**. `eager` loads a tool up front (`_meta`
  `anthropic/alwaysLoad`, through mcp 2's handler API). `guide` puts the first paragraph of the
  description in the system prompt (`TOOLS.md`), which is what makes Claude reach for it.
- Every tool can be turned off in Settings → Tools (`mcp_disabled`) except one marked
  `configurable=False`: the `guide` tool only explains formats of features that have their own
  switch and shows up with them, so it is never listed and `mcp_disabled` ignores it.
- `ask_component` lives in `mcps/components.py`: every value is a string, an
  `id` means the element carries a value, labels travel as keys, `show_if` also drops the value,
  validation is client-side. `mcps/media.py` is the one table of what renders inline.
- **Adding an element** (no generator): `TYPES` + `LEAF` and its line in `DESCRIPTION`;
  `ComponentElement` in `client/.../data/chatModels.ts` and `toElement` in
  `.../services/chatSocket.ts`; the `{#if}` chain in `ComponentElements.svelte`; the `summary` in
  `ComponentBlock.svelte`, which must keep `secret` values out of the chat, and its validation;
  `en.json` and the other catalogs.

## Databases

`core/databases/engines.json` is the engine catalog (dialect, driver packages, port, read-only
preludes, timeout, binary literal, hidden schemas, URL options, `quote`, `auto_increment`,
`identity_sync`, `identity_insert_on/off`), with `defaults` and `extends` for the families.
Connections are `file`, `server` or `url` (`custom`, which borrows its backend's rules through
`spec_of`). Every data call takes a `Scope` (connection and database), one engine per scope.

- A driver install pins every requirement of `cconnect` at its installed version, so it never
  moves the server's packages. Engines with the same `packages` share one driver (`driver_of`).
  A driver counts as installed when its distributions are on disk (`importlib.metadata`).
- An update keeps the drivers. `uv tool upgrade` removes everything its receipt does not list,
  so `repo.upgrade_command` runs `uv tool install --upgrade --with <installed drivers>`
  (`kept_packages`), which also writes them into the receipt.
- A database file opens without a connection (`open_file`): the engine comes from the file's
  header (`signature`), the entry lives in memory under a `file:` id, and `NullPool` holds no lock.
- Nothing in `database_data` trusts the client. Reads and writes are told apart by sqlglot,
  failing closed: only SELECT, set operations, DESCRIBE, SHOW, EXPLAIN of a read and a PRAGMA
  without `=` read; anything else writes and takes the key. A read runs in a transaction that is
  rolled back, after the engine's read-only preludes.
- A `schema` in the scope (`db_query`, `db_execute`, the console, a query export) looks names
  without one up there and only for that call, through the engine's `schema` in `engines.json`:
  `transaction` (PostgreSQL's `SET LOCAL`) inside a transaction, else `session`, after which the
  connection is invalidated so the pool never hands the schema on; `silent` engines check it exists
  first. An engine without `schema` refuses with `NO_SCHEMA`.
- Each statement answers on its own (`results`, with `kind` and `effect`). Writes return the rows
  touched where `returning` allows (`clause` or `cte`). A CREATE or ALTER is reflected on its own
  connection right after it runs; an ALTER also carries `changes`. A statement no transaction
  admits (`OUTSIDE_TRANSACTION`) runs in autocommit after `release_others`.
- The WHERE filter must be one reading statement, with colons escaped and closed on a newline.
- Every query has a deadline: the engine's statement timeout, or a timer that calls the DBAPI's
  `cancel` / `interrupt`.
- Optional reflection runs in its own session (`_probe`): a failed statement aborts the rest of
  the transaction in PostgreSQL and DuckDB.
- Tables are rebuilt from columns and primary key, never autoloaded: duckdb-engine cannot reflect
  under SQLAlchemy 2.1, so the catalog carries DuckDB's own `columns` / `primary_key` queries and
  `declared_type` maps types through sqlglot.
- Claude's tools answer in text (`mcps/databases.render`), read back by `statements_of`, so the
  two change together.
- Cells leave JSON-safe (`cell`); exports keep full values: CSV with a BOM, SQL through each
  column's literal processor.
- A SQL export is a dump built from the catalog, never `pg_dump` (`export_dump`, for a table, a
  schema or the database): tables in foreign key order, indexes, streamed inserts, then views.
  Function defaults go in parentheses (SQLite). Sequence-fed columns use `auto_increment`,
  `identity_sync` moves the sequence, `identity_insert_on/off` wrap SQL Server's inserts.

## Devices

`core/devices/tools.json` pins the tools: Google's platform-tools archive per platform and
scrcpy's server, each with its URL, size and SHA-256. `services/device_tools` finds adb on the
PATH, in the SDK (`ANDROID_HOME`, `ANDROID_SDK_ROOT`, the default folders) or in
`paths.ANDROID_TOOLS_DIR`, where `install()` downloads what is missing; nothing is bundled.

- `services/adb` speaks adb's host protocol on its socket (`%04x` length, `OKAY`/`FAIL`), starting
  the server when nothing listens. A host service such as `host:pair` answers `OKAY` and may still
  reply `FAIL` with its message, which `Connection.string` raises. Pushes, installs, pairing's
  crypto and the emulator console go through the binary (`run`).
- `services/devices.hub` is **the** state: `host:track-devices-l` is a push stream and
  `services/discovery` browses the Wi-Fi debugging services itself with zeroconf on every
  interface (adb's own discovery misses them on a machine with several adapters), so the panel
  never polls. `GET /devices` answers the snapshot at once, `scanning` until adb's first list
  arrives; only the tools and pairing wait for it (`ready`). Each authorized device is
  described once with `getprop` and remembered in
  `devices` by its hardware serial (`ro.serialno`), the same over USB and Wi-Fi; emulators are
  never saved. A QR pairing waits for the `_adb-tls-pairing._tcp` service whose instance name is
  the one in the code, then pairs. A `_adb-tls-connect._tcp` service named after a saved serial,
  or on a host paired this run, is connected once per address (`_auto_connect`), and a saved
  entry answers with the discovered address, so the port Android changes never has to be typed.
- Emulators come from the AVD folder (`ANDROID_AVD_HOME`, else `~/.android/avd`), never from a
  process, and start detached from the server with no snapshot. While one boots, its AVD name
  comes from the emulator console (`adb.console`), since `getprop` needs adbd. Each emulator adb
  lists is a row of its own in Processes (`processes.owners`, kind `emulator`, found by its
  `-avd` argument), stopped through the hub behind the key.
- `services/device_screen` runs scrcpy's server on the device (`adb reverse` first, `adb forward`
  with a bounded connect retry when the device refuses reverse) and turns its stream into the
  browser pane's frame wire (`services/frames`): the config packet is prepended to every key
  frame, the codec string comes from the SPS, and viewers without WebCodecs get JPEGs decoded on
  a thread with PyAV. One session per device, shared by its viewers, stopped with the last one.
- Every route and tool takes the key (`devices` in `KEYED_CAPABILITIES`); the panel's socket and
  each screen socket read it from their opening message. A turn with the capability also gets the
  folder of that adb first on its CLI's PATH (`claude_runtime._adb_env`), so Bash runs the same
  adb the panel uses, and `ADB_SERVER_SOCKET` aimed at a door of its own (`services/adb_relay`,
  opened and closed with that CLI). The door reads the device each connection names (by serial,
  `host-serial:` or the transport id adb's server answers) and claims it for the chat, with the
  same refusal the device tools give, then relays the bytes to adb's server. An APK to install is an absolute path on the machine (the panel's picker,
  the tool) or a path inside Shared or a project.

- `services/emulator_catalog` creates emulators from Google's repository or from an image file, in
  the SDK's own layout so Android Studio recognizes them, and writes only inside the SDK folder.
- An Android device's shared storage (`/sdcard`) is `services/device_storage`, behind the key on
  `/devices/{serial}/storage…`: adb's sync protocol for listing, reading and writing (`LIS2`, `STA2`,
  `RECV`, `SEND` on the socket, streamed with no copy on the server), `exec:` for the rest and `dd`
  for a byte range. Moves and copies follow `services/file_tree`, the one rule Shared also follows
  (folders merge, files clash, `keep` numbers the copy). Save to Shared answers one line per percent
  (`lines_response`) and lands through `shared.arriving`, a hidden `.part` like any upload, so a
  cancelled request leaves nothing.
- `services/screen_elements` reads what a screen holds: `uiautomator dump /dev/tty` through
  `exec-out` on Android (no file left, it waits for the screen to settle), WDA's `/source` on an
  iPhone, both in pixels of the screenshot. `device_ui` prints it one element per line and
  `device_input`'s `target` touches an element's centre, refusing when several answer.

## Connections

`services/connections.hub` is the state of the panel, behind the key (`connections` in
`KEYED_CAPABILITIES`): `ssh_hosts`, `ssh_keys` and `vpns` in the database, `tailnet` read from the
`tailscale` CLI, and the open tunnels.

- `services/ssh` connects with asyncssh, pins the host's key the first time and answers `host_key`
  when it changes. A host's system comes from its banner when it names Windows, else from a POSIX
  probe; a probe that closes the connection is not run again on that host until it is saved again or
  the server restarts. A host that goes through a VPN dials that VPN's loopback SOCKS5 proxy.
- A VPN is a wireproxy process, pinned by SHA-256 in `core/connections/tools.json`: the system's
  routes never change, and the system's own VPNs are only read.
- Claude reaches only what the person allows: `mcps/connections._guarded` refuses a host that
  would reuse the key or the address of one it may not use, and moving a host asks for its
  password again, so a saved one never goes to another machine.
- `/connections/ports/{port}` carries a port of the server to the device over a WebSocket
  (`client/src-tauri/src/ports.rs`).

## Configuration

Environment variables, declared in `core/config.py`. A checkout's `backend/.env` is loaded by
`core/paths` before any path is computed, so the supervisor and the server it runs agree on the
data folder and `cconnect restart` reaches both. What the server generates (the security key, the
access token) lives in the data folder's `config/.env` in both ways of running, so a checkout
pointed at an installed server's data shares its keys. The table lives in the root `README.md` only.

## Conventions

1. **Routers stay thin**; logic lives in `services/`, new integrations get their own module.
2. **No comments.** A one-line descriptive docstring only when a constraint cannot be expressed
   in code.
3. **Imports at the top**, except the deferred `claude_agent_sdk`.
4. **Subprocesses that print text use `encoding="utf-8", errors="replace"`** (Windows is cp1252).
5. **Auto-reload only in a checkout on Linux/macOS**, never in the installed package (every
   `pip install` would restart it), excluding the data folder and `sys.prefix`. On Windows it
   breaks the CLI subprocess, so restart by hand.
