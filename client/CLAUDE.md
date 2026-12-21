# CLAUDE.md — client (Svelte + Tauri)

Desktop, web and Android from one Svelte 5 + Tauri 2 codebase, against the backend contract.
Assets and the web build are named `cconnect-tauri`.

```
src/
├── App.svelte              # routes, window-level keydown / drag guards
├── app.css                 # global rules + keyframes
└── lib/
    ├── app/                # navigation (URL routing per screen)
    ├── data/               # models, settings, format helpers, time, previewKind
    ├── design/             # tokens.css, themes, fonts, backgrounds, packs/
    ├── i18n/               # one JSON per locale
    ├── markdown/           # the Markdown renderer and its cconnect blocks
    ├── platform/           # isTouch, layout, desktop, appWindow, polyfills
    ├── screens/            # one folder per screen
    ├── services/           # backend clients
    └── ui/                 # the shared toolkit
src-tauri/                  # Rust side + gen/android (committed)
```

## Rules

- **Svelte 5 runes only.** Actions (`use:x`) have no `update` hook: reactivity inside one needs
  its own observers, or an `$effect` that calls back into it.
- **Reuse the toolkit** (`ui/`: `PopupMenu`, `MenuSub`, `MenuItem`, `InputField`, `ListRow`,
  `CompactDialog`, `ConfirmDialog`, `CardPanel`, `ScrollCard`, `FloatDock`, `TabPager`,
  `ZoomPane`, `DropOverlay`, `MarkdownText`, `CodeBlock`, `gridHeight`, `fileDrop`,
  `sharedFileActions`, `ListDrag`…) and the shared data helpers (`data/time.ts`, `sessionInfo`,
  `EnvironmentSlots`, `Redial` in `services/socket.ts`). Never fork a variant.
- **There is no twMerge.** Two conflicting utilities both land in `class` and CSS order picks;
  resolve with a prop or a conditional, never by appending a class.
- Menus, tooltips, dialogs and popovers are **bits-ui**. Menus open with `align="start"` and
  `layout.menuPadding`. On touch a `MenuSub` drills down in place (`ui/menuDrill.svelte.ts`); on
  the desktop it opens through a `Portal`, because the viewport's mask clips anything inside it.
- `AppTopBar`'s control strip clips its corners (`SCROLL_ROW_CLASS`): a search field goes in its
  `search` slot.
- Every string goes through `t()`. `en.json` is the base and the fallback. Plurals are uppercase
  CLDR suffixes; every catalog has every key the base has plus its language's extra forms, a
  language without inflection repeats `_OTHER` under `_ONE`, and outside English every form
  carries `{1}`.
- `platformName()` says which build runs (`"web"` outside Tauri); anything that depends on the OS
  asks `systemName()`.
- Svelte reruns a derived that a component reads while it is destroyed, with the old values, and
  keeps that run's dependencies. A shared derived (such as `panes.list`) reads all its inputs
  before branching, or it stops updating.

## Packs (`design/packs/`)

The built-in packs and the format are the backend's: the build globs `backend/core/packs/**`,
`opened.rs` compiles the schema in, and `design/packs/reader.ts` must validate exactly as
`backend/services/pack_format.py`. Pack icons and previews go through `services/imageCache`;
Shared, project files and chat media never do.

## Pixel grid (`ui/gridHeight.ts`, `design/tokens.css`)

Scroll positions land on whole **device** pixels, so anything that grows in the message list
must be a multiple of one or the content shifts.

- `theme` publishes `--px-grid` (`1 / devicePixelRatio`) and the chat tokens round to it inside
  `@supports (width: round(1px, 1px))`. Let CSS round; never hardcode snapped values.
- `gridHeight` rounds a node's height up to the grid: `calc-size()` where Chromium has it, else a
  `ResizeObserver` that pads to 1/64 of a device pixel, with no epsilon.
- Measure at a real scale (`--force-device-scale-factor`); CDP's emulated scale lies.
- `content-visibility: auto` is not usable in the message list.

## Chat scroller (`screens/chat/ChatScroller.svelte`)

One component owns the viewport for `MessageList` and `SidePanel`, with an exported API.

- `follow` sticks to the end; the `ResizeObserver` re-pins to the end, or to `pendingTop` while a
  hold is in place. `ownTop` tells our scroll writes from the user's.
- `atBottom()` is also true when nothing scrolls.
- The content stays a column of `--chat-column` at most (`CHAT_COLUMN_CLASS`) unless
  `chat_full_width` is on. The scroller keeps the panel's width, a narrower column is translated
  by half the scrollbar (`shift`, from the scroller's own measure), and `--viewport-shift` /
  `--viewport-inset` move the rounded mask with it. `provideColumnShift` hands that shift to the
  blocks, since moving the column changes no size a `ResizeObserver` would see.
- Long block heads (collapsibles and code blocks, nested ones included) use native
  `position: sticky`, stacked by `stickyHeads` (`top: var(--chat-head) * level`).
- Which blocks are open is a `BlockExpansion` owned by the chat state (or the quick chat), never a
  prop the list writes into. A head opens and closes through `toggleBlock(id, expansion)`, and
  anything that grows goes through `grow`, which keeps the end pinned when it was there.
- `MessageList` mounts all its rows in the frame that shows the chat, never a few at a time nor
  after a first paint: the previous chat stays on screen until the next one is ready, with no
  empty frame between them, and the scrollbar never shrinks while rows arrive.
- A chat's refresh before its socket opens reuses the capabilities and settings `serverSettings`
  remembers for that server and account (`knownFor`); `ready` fetches them fresh, both at once.
- History pages in on scroll but never across a compaction: past it only **Earlier messages**
  loads (`loadEarlier`), and those messages carry `beforeCompaction`, which drops Fork.
- `#transcriptOwner` names the session whose transcript `messages` holds. A chat whose history
  request fails still starts its session, and `attached` reloads the missing transcript
  (`#recoverTranscript`) keeping the live replay; never load a transcript over a replay.
- The composer's ↑/↓ history keeps no list of its own: `userHistory()` is the server's
  `earlier_prompts` (the prompts before the loaded page, sent with every page) followed by the user
  messages on screen and the queue, so it follows paging, Earlier messages, compaction and what
  other devices send. A long press on Send (`contextmenu`) lists the same history, and the `!`
  menu (`shellHistory`) takes its commands from it. Send is `aria-disabled`, never `disabled`: a
  disabled button gets no `contextmenu`.
- A `!` command is sent with `chat.send` as a bare `<bash-input>` (`shellInput`). A user row
  without `<bash-stdout>` is still running (`shellRunOf` gives `code: null`); `shell_output` fills
  that row's `shell` and `shell_exit` swaps in the prompt the CLI got.

## Windows (`platform/appWindow.ts`)

The main window and the Companion each run the whole app: a Tauri window on the desktop, an iframe
in Document PiP on the web, `CompanionActivity` in an Android bubble.

- `appWindow.ts` alone knows which one it is. The rest asks `can` (services, routes, split, layout,
  views…), never the window's name.
- They sync through `platform/storage.ts`, a reactive mirror of localStorage: read with `store.get`
  inside a derived and write with `store.set`, with no copy of your own. What belongs to one window
  goes in `windowStore`, or is a setting marked `perWindow`.
- A view the Companion offers is listed in `COMPANION_VIEWS`.
- A window that only helps another (the crop, the circle's notice) is an entry of `HELPERS` in
  `main.ts` and a label in window-state's denylist, and takes the accent with `borrowAccent`.

## Panels (`screens/chat/panes.svelte.ts`)

Chat and Agents sit in either panel with their own tabs (`tabs`, `agentTabs`); tools are
single-instance and swap. A view added to `DEFAULT_PANE_BAR` also lands in customized bars
(`withNewDefaults`). `contextRole` gives a tool its environment, terminal folder and project.
The desktop's right pane sets the compact `--page-inset` (`COMPACT_INSET_CLASS`); a view that
expands with `fixed inset-0` inside it puts the full one back (`FULL_INSET_CLASS`).

## Databases (`screens/databases/`)

- A database object and a project file share one slot (`app/viewer.svelte.ts`): opening one
  closes the other.
- The tree, console drafts, loaded nodes and open tables live in `services/databases.svelte.ts`
  per environment, so they survive remounts. The tree derives its missing loads (`pending`), a
  load marks its node before awaiting, and `forget` reloads what is expanded. A table keeps its
  view there (`tableViewOf` / `saveTableView`) and loads only while `rows` is `null`.
- On a gated server even listing connections needs the key, so the list is kept per stored key,
  and every change goes through a `KeyGate`. A list that key was refused for stops counting once
  the key is accepted anywhere (`securityKeys.unlocked`), so the screen asks for it again.
- The console's text is its draft (`draftOf(...).sql`). It clears its previous failure only once a
  run succeeds.
- Tree rows hand a `TreeMenuTarget` to `DatabasesView.treeMenu`. **Query in console** quotes with
  `sqlIdentifier` and the engine's `quote`; every export ends in `deliverExport`.
- A console carries a schema when it opens from a query that named one: its draft is kept per schema
  and every run sends it.
- `db_query` / `db_execute` rows draw with `QueryBlock` under the `ToolUse` mod site, in the
  `action` tone (Claude Code's own work stays `process`), each part held to `CAPPED_HEIGHT`. Its
  chips and **Open SQL console** need a saved connection (`query.saved`).
- `DataGrid` never selects its header or row numbers, selects cells only where a row does not open
  on click, and right-aligns numbers from `kinds`, or from the values (`kindsOfValues`).
- A database file's preview (`DatabaseFile`) reuses `DatabaseTree`; the extensions come from the
  backend's `engines.json` at build time.

## Devices (`screens/devices/`)

- The panel's state is the server's `state` snapshot, kept per environment and per stored key in
  `services/devices.svelte.ts` and pushed over `/devices/ws`; the list has no refresh. Locking
  and the `KeyGate` follow Databases.
- `DeviceScreen` paints with `ui/framePainter` like the server browser and talks to
  `/devices/<serial>/screen` through `services/deviceScreenSocket.ts`; touches go out in the
  video's pixels, so the canvas scales them from its own box. The keys row is `ui/SoftKeys` with
  `deviceKeys.ts`, the same component the terminal uses.
- **Files**, in an Android device's menu, is `DeviceFiles`: `screens/shared/SharedScreen` with a
  `FileStore` (`fileStore.svelte.ts`) whose `ListedWatch` lists each folder once and again only on
  Refresh or after an action of its own. `store.shared` turns off what only Shared has (archives,
  temp, links, Mention, Compress, dragging to the chat). Save to Shared and Attach go through
  Transfers one file at a time, with the server's progress, and the finished row opens the copy.
- The pair dialog's QR is `ui/QrCode` with the `WIFI:T:ADB;…` text the server makes. A pairing
  (QR or code) moves the dialog to the Address tab with the phone's IP, since adb only connects
  by itself where mDNS works; the dialog closes once a device with that address is listed.
- Install APK, in a device's menu, opens `ui/PathPickerDialog` on the server's files, whose
  `onUpload` button takes a file from the client device instead (an upload to Shared). Logcat
  opens inside the pane (`DeviceLogcat`, the terminal surface
  without keys or tabs) and closes its session on the way back. An action's failure is a red
  `ui/AlertTip` in the pane header, a tooltip that opens on hover or on a tap like the context
  ring; it clears once read or with the server's next snapshot. adb being down is the list's
  empty state with Retry. A refused key shows the locked state before anything else, and the
  list draws a progress only while the server waits for adb's first list (`scanning`).

## Mods (`screens/mods/`)

`ModSurface` (one per chat) holds the snapshot, `ModSite` measures a site and asks for its tree,
`ModTree` draws it, and `ModClient` runs a plugin's client module in a worker under a watchdog.

- The cell is `modGrid.gridOf`, stretched so a row fills its box. `ModFit` zooms only a tree
  drawn for the current columns (`drawnFor`); until the new drawing lands the old one keeps its
  width (`hold`).
- Every `Text` is `min-w-0`, as Yoga lays out an Ink row.
- The band asks for fewer columns instead of wrapping; `needs` stops it oscillating.
- A site's padding is derived, not measured in an effect.
- `ModInline` sets the grid's CSS variables only while a mod draws there: on every row they
  restyled the chat right after it mounted and forced a second layout.
- One render in flight per site; a change while pending redraws when the reply lands.
- `ready` calls `rebind()`, not `reset()`. The snapshot that arrives while attaching applies at
  `attached`, and the conversation publishes once its renders are answered (`whenDrawn`).
- Text uses the interface font; monospace only for art (`monoRun`, `monoText`). Box-drawing
  glyphs are SVG masks per cell, with the arm placed by `ruleAxes`.
- Android's WebView paints `color-mix(…, transparent)` dark: use `withAlpha`.
- A mod's look (`$.theme.set`) is the `Theme` site. `ChatView` mounts its `theme` and
  `backdrop` sites only while the surface is attached and the chat background is **Claude**
  (`MOD_BACKGROUND`), and `mods.look` (`toModLook`) joins both answers. It is null while
  `serverStatus.unavailable`; a reconnection keeps the last one.
- `ModBackdrop` draws a look's still ground or its scene's `Svg`, `ChatBackdrop` the person's
  own background, both under `artFrame`. Named colors resolve through `lookColors` (the CLI's
  `make-colors.js` graph) from the look's `inputs` in its scheme, else `APP_COLORS`.
- `lookCssOf` (`chat/backdrop.svelte.ts`) builds a look's palette (`lookStyle`: the `--c-*`
  tokens, the accent, `color` and `color-scheme`, never `background-color`) and appends
  `glassRemapStyle` over a backdrop. `ChatScreen` sets it on its root and `ChatView` on its top
  bar and body, which paints `background` only without a backdrop. A look without colors for
  its mode uses CConnect's default theme of that mode (`DEFAULT_THEMES`), never the person's.
  Hand-written CSS names `--c-…`, never `--color-…`. A look's `codeTheme` reaches code blocks
  through `syntaxScope`.
- The desktop frame: `surface` is the gutter, the centre and right panes are `background` cards
  (`paneCardClass`), the left pane a `surface` card whose outer clips the width transition while
  its content keeps a fixed width. Over a backdrop a card showing a chat (Claude or ACP) drops
  its background for the band and gets a hole in the gutter veil (`holePath`); other cards use
  `PANE_GLASS_CLASS`. No borders, no rings on tabs.
- The window has one theme, owned by one chat (`owner` in `ChatScreen`, published in
  `windowBackdrop`): the focused pane's chat if it draws a backdrop and has a look, else the
  other pane's, else any chat that draws. Only `ChatScreen` draws backdrops, the veil and the
  bands. A chat that is not the owner drops its look and inherits the owner's palette; each pane
  keeps its environment's accent. On mobile the secondary layer, while up, is the only candidate
  and draws the art itself (`layerArt`); the drawer stays outside the themed root.
- `VeilBand` covers the chat column (`veil-column`, edges masked by `veil-fade`) with a flat tint
  (`veilOf`: a scene's own, else `DEFAULT_VEIL`), only while «Soften background»
  (`background_veil`) is on. No blur and no `backdrop-filter`: either repaints with the art on
  every frame.
- Over a backdrop `glassRemapStyle` turns `surface`, `surface-nested` and `surface-variant` into
  `card-bg` and `nested-bg`, and `hover`, `on-surface-variant`, `faint`, `outline` and
  `outline-variant` into their `-glass` versions; a scene's glass `tint` tints the blocks instead
  (`glassStyle`). A block paints its tint once: its head and a `CodeBlock`'s `pre` paint none.
  `derivedColor` is the one reader of a derived rule.
- Over a backdrop an expanded block's sticky head is opaque: `HeadVeil` paints in it a strip at
  the top of `[data-chat-viewport]` (`position: fixed`, the head's height) holding the window
  art as a still image (`windowVeil().still`), the band and the block tint, so it looks
  see-through yet hides what scrolls under it with no work per frame. It measures on a resize and
  on a column shift, never on scroll. Nothing above a chat's heads may create a containing block
  for fixed elements (transform, filter, contain).
- The quick chat sheet (`SidePanel`) is a surface and a content sheet that slide by the same
  pixel `transform` (composited); the surface runs under the composer and behind the system bar
  (`--composer-height`, a CSS variable since an outroing component's props freeze), the content is
  clipped by a body-sized box, and on mobile the surface is only the panel tint over the band.
  `onAttach` is null while it is open.

## Browser (`screens/browser/`)

- **This device** (`deviceBrowser.svelte.ts`) drives native webviews through
  `deviceEngine.browserCall` (`browser.rs`, or `Browser.kt` on Android), placed every frame over
  the panel. On Windows the app's region is carved around it (`browserLayer.ts`); elsewhere the
  page hides while something covers it.
- **Server** (`services/browserSocket.ts`): the backend's Chromium, running only while `watch`ed.
- Home is a blank page on both sides (`blankPage(url)`, the server's `home` message).
- A right click or a long press on a link or image opens the app's menu on both sides
  (`browserHold.ts`, `ui/FileActionsPopup`: a menu at the pointer, a dialog on touch); the page
  reports it through `backend/core/scripts/page_hold.js`. Save, Save as and the downloads a page
  starts all go to Transfers, named by `downloadName` (`data/paths.ts`): this device fetches them
  with the page's cookies (`browser_download` in `browser.rs`, the download bridge on Android),
  the server streams them from its Chromium (`/browser/download/<token>`, `/browser/fetch`).
- `backend/core/scripts/page_blobs.js` keeps each `Blob` a page turns into a URL until 30 s after
  it is revoked, so a `blob:` download is read without `fetch`, which the page's CSP may block:
  Android hands it over the `cconnectBlob` message channel (`browser_blob`, `Downloads.receive`).
  The frame that holds it offers it on that channel when its link is clicked (`page.js`), checked
  against the blob's origin, so a blob from an iframe comes from its own frame.
  A `data:` URL is decoded in the app (`dataUrlBlob`), never fetched: the app's CSP refuses it. A
  POST that answers with a file (`posted` from `page.js`) is left to the desktop engine, and on
  Android it shows as failed instead of being asked for again.
- The ad blocker (`shield.rs`) answers per request on Windows and Android and compiles to
  content-blocking rules on macOS and Linux; local and tailnet hosts are never blocked. A proxy
  change needs `browser_restart` (WebView2 takes it only at launch).

## Server files (`services/mediaSource.ts`, `services/pageSource.ts`)

- `fetchFile` is the one way to read a served file (`sharedProfileOf`, `fileHeaders`,
  `cache: "no-cache"`). `fileHeaders` gives credentials only to a URL its environment serves
  (`servedBy`); `sharedProfileOf` falls back to the active environment for any URL.
- A web URL no environment serves goes through `serveFile` without credentials or version: the
  apps open it with `media_open` (no CORS in Rust), the web through the active server's
  `/remote-file` (capability `remote_files`, awaited with `settledCapabilitiesFor`); `blob:` and
  `data:` stay as they are.
- Video, audio, large images and PDFs go through `serveFile`: in the apps a loopback server
  (`media.rs`) forwards range requests, one port per file because Chromium allows six connections
  per origin, and one upstream connection per request so a request nobody reads never holds back
  another. While a file is open in a player, the bytes already fetched stay in the app's cache
  folder and are served from there again; closing its last player deletes them. A custom protocol
  cannot do it on Android. Android allows cleartext only to
  `127.0.0.1` (`network_security_config.xml`).
- HTML goes through `ui/PageFrame.svelte` and the server's `/api/pages`, on its own origin. The
  apps fall back to `preview_open` and the `preview` protocol (`preview.rs`), since a `blob:` page
  inherits the app's CSP. `tauri dev` applies no CSP: check CSP in a build.
- `PageFrame` never leaves a browser error page in view: a navigation to a page or file the server
  (or `preview.rs`) does not know gets a page that posts `missing` on the `cconnect-frame` channel.
  A forgotten page is opened again; a missing file shows the app's own state. While its server is
  unavailable the frame shows `ServerUnavailable` and reopens when it is back.
- A served page never adds to the window's history: the frame script (`backend/core/scripts/page_frame.js`)
  turns its pushes, links and `#` navigations into replacements, since the app's Back closes the
  view. `historyLedger` keeps the position of each of its own entries, so Back still lands on the
  previous screen past entries some other frame left.
- A file linked before it exists waits on its shared folder (`services/sharedArrival.svelte.ts`).
  A loaded image follows its file (`followSharedFile`) and swaps in off screen.
- Media blocks share `.media-frame` and their sizes (`ui/mediaFrame.ts`), centred at 4:3 and never wider
  than the column: `pictureFrame` for images and videos, the larger `documentFrame` for pages and PDFs,
  whose width audio takes too. Each has its compact size, for forms and tool results.

## Media player (`ui/MediaPlayer.svelte`)

- Every audio and video plays in `MediaPlayer` (file preview, gallery, chat card, playlist); no native
  `controls`. Icons are lucide; play, pause and the skips take `fill="currentColor"`, and
  `SpeakerIcon` fills only the speaker.
- The video controls span the whole frame, like the native ones, not just the picture. On touch,
  `pointerleave` fires on every lift, before the `click`, so leaving only hides them for a mouse;
  hiding them there sent the tap on a button to the video underneath.
- The poster is an `imageSrc` layer until playback starts, so a still already painted in the gallery
  shows in the same frame; there is no `poster` attribute.
- A chat player hands its position over when it expands (`handOff`, `ui/mediaHandoff.ts`); the
  player that mounts with that URL resumes there.
- `AudioCard` is the chat's audio: one track (a lone `![](x.mp3)` through `MarkdownImage`, or a
  `playlist` of one) shows its title and the player, like a lone image or video; more tracks list
  their rows above one player, which moves on when a track ends. Capability `media.markdown_audio`
  tells the server to offer `![](x.mp3)` to Claude. Inside a chat gallery of several items an audio
  file takes the media frame instead (`MarkdownImage framed`), drawn by `ui/AudioStage.svelte`
  with `mini`.
- `ui/AudioCover.svelte` is the one cover-or-note render: the preview's stage, the chat frame and the
  strip's tiles.
- Volume: a slider beside the speaker where a pointer has room (`@sm`); on touch or in a narrow
  player the speaker opens a menu with a `MenuSlider`. Both move in 1 % steps.
- The gallery takes audio too (`AudioStage`, cover tiles in the strip) and moves on the same way,
  playing the next track only when the previous one ended (`continuing` in `FilePreview`).
- A gallery's neighbouring audio slides mount their player too (`active={false}`: paused, metadata
  read), so the seek bar never drops out mid-swipe. A playlist track passes its `duration` until the
  file reports its own; until then the seek bar is `pending`, which waits without looking disabled.
- Full screen is the frame itself. `platform/fullscreen.svelte.ts` feeds `BitsConfig defaultPortalTo`
  in `App.svelte`, so every bits-ui portal (menus, tooltips, dialogs) lands inside the element that is
  full screen.
- Full screen turns a phone sideways: the Android app forces landscape unless auto-rotate is on
  (`Fullscreen.kt`), mobile web locks `screen.orientation` until it leaves. The expanded preview never
  turns.
- A video's picture zooms like an image (`ZoomPane`, `doubleTap={false}`) in the preview and the gallery
  (`zoomable`) and in full screen, by wheel and pinch only: click and double click stay play and full
  screen. Leaving full screen resets it. `ZoomPane` captures the pointer only past `TOUCH_SLOP`, so a
  tap on a zoomed video still reaches it.
- The audio preview shows the cover the server extracts (`audioCoverOf`, `?size=`, capability
  `audio_covers`) or `AudioCover`'s placeholder, and the tags from `services/fileInfo.ts`; it asks
  for the cover only when that file info says there is one.
- **Information**, first in the preview's menu (`FileInfoDialog`, rows in `fileInfoSections.ts`), reads `/shared-info` or
  `/projects/<key>/info` when the server offers `file_info`.
- The system's media controls go through `platform/nowPlaying.ts`: the player that started playing last owns them
  (`report`, `release` with a short grace), and their actions come back to its controls. Android shows a Media3
  notification (`Media.kt`, `window.AndroidMedia`); everywhere else it is `navigator.mediaSession`, which WebView2 and
  WebKitGTK already publish to the system, so the desktop has no native code (a native session in Windows showed a
  second entry). Windows names that entry "Unknown app", after `msedgewebview2.exe`; the app cannot set it.
- Tapping the Android notification calls the owner's `reveal`, which the player's container gives it
  (`provideMediaSource`): a chat shows itself through `notifier.activate`, a pane uncovers the chat screen
  (`uncoverChatScreen`), a preview overlay is already on top, and a browser tab comes back through `browser-reveal`.
- A browser tab reports its media through `page.js` only on Android (`reportsMedia`), which keeps a playing tab
  visible so it is not paused; on the desktop the engine publishes it itself.

## Install links (`data/installRequest.ts`, `screens/install/`)

Every link (`cconnect://install/<kind>?…`, Cursor's `mcp/install`, the chat's `install` block)
goes through `installRequest.ts` and ends in `InstallDialog`, which installs through its own
`createHttp` for the chosen environment; packs go to `packOffers.offerRemote`. The desktop gets
links from `opened.rs` (the bundler registers the scheme, so `tauri dev` cannot test it) and
Android from `MainActivity` (`window.__cconnectOpenLink`).

## Markdown (`markdown/render.ts`)

`MarkdownText` takes a `flavor`: `chat` renders no HTML; `note` and `document` render GitHub's
allowed HTML, cleaned by `markdown/githubHtml.ts`. Relative images load beside the file through
`imageSrc`. A list holding a fenced block becomes a `list` segment drawn by `MarkdownText`. A tight
item's hidden paragraph is rendered as a `<div>` (`blockTightParagraphs`): bare inline HTML in the
item's flex column would put every run on its own row.

## PDF (`screens/shared/PdfView.svelte`)

pdf.js's `PDFViewer` renders every PDF except the wide desktop's full preview, which keeps the
system viewer. Never override `--scale-round-x`. The user's zoom is its own state. Keep pdf.js's
renderer worker (`GlobalWorkerOptions.rendererSrc`) off, or pages blank during a resize.

## Small rules

- Durations come from `ui/motion.ts`: `PANEL_MS` for sheets that open with content, `TOGGLE_MS` for
  small pieces that change size, both with `PANEL_EASING`.
- A dialog that switches or filters its content (catalogs, pickers) is `CompactDialog fullHeight` and
  keeps the previous list while the next one loads; `CenteredProgress` only on its first load.
- Every modal `Dialog.Content` has a `Dialog.Overlay` and `preventBodyPointerEvents={false}`: bits-ui
  otherwise sets the inherited `pointer-events` on the body, restyling the whole page on each open
  and close. A panel whose choice mounts something heavy closes first and does it in
  `onOpenChangeComplete` with `afterPaint` (`TabSwitcher`).
- Plugin updates run on the server: `data/pluginUpdates.svelte.ts` keeps each environment's
  `plugin_updates` map from the list socket (and from `/claude/plugins` on load). A card shows the
  plugin's state in place of its on/off label, the detail disables its actions meanwhile, and
  `finished` reloads the list. `latest` draws the update tag and the accent line in the detail.
  Update all sits left of the add button on plugins and marketplaces, on every layout.
- `ZoomPane`: zoom anchors at the pointer, panning is unclamped, `<img draggable="false">`, and
  `touch-action: none` only while zoomed.
- Every history write goes through `app/historyLedger.ts` (`navigation.push` / `replace`,
  `dismissStack`), never `history` directly.
- An element that drags sideways by itself declares `OWN_SWIPE` (`ui/swipe.ts`), and every
  hand-made swipe leaves it alone.
- Inside a `temp` item the Shared screen shows when that item goes (`watcher.holder`), and the line
  opens the same `ExpiryDialog` for it.
- «Waiting» (`WaitingBlock`) lists the Code Mode scripts still running, each one leading to its row,
  before the background tasks.
- `MarkdownText` decorates and handles only the links it owns (`linkOwner`, `ui/linkOwner.ts`); a
  component whose DOM brings its own links, like pdf.js's annotation layer, declares `OWN_LINKS`.
  Its icons are clones of one set of templates per window (`ui/markdownIcons.ts`), never mounted
  per message.
- Icons repeated on every row (reply actions, copy, block heads) render through `ui/CachedIcon`:
  lucide draws each icon once per set of props and the rest reuse its markup. Only lucide output
  (`svg.lucide-icon`) without function props is reused; anything else renders as it is.
- `TooltipIconButton` and `TooltipWrap` are plain elements that point the window's one tooltip
  (`ui/windowTips.svelte.ts`, `WindowTip` mounted on first use) at themselves on hover or a long
  press. It closes when that element scrolls, hides, turns disabled or leaves the page.
- `hasFiles(event)` gates every drag handler, or dragging text raises the file overlay.
- Every QR the app draws is `ui/QrCode` (`uqr`), and `ui/QrDialog` shows one or several. The
  environment code is written and read in `data/qrPayload.ts`, the same JSON the server command
  prints; a code with only a URL is an environment without credentials. The security key goes in
  only when the person includes it.
- What needs the server declares it (`needsServer` on `TooltipIconButton`, `MenuItem` and
  `Button`, `serverStatus.allows` elsewhere) and turns off while it is away, never hidden.
- `FindBar` is the one find bar, for the window (`app/pageFind.svelte.ts`, desktop only) and the
  terminal; `lastFind` keeps the last search in memory, never in the store.
- A command, typed or picked, goes out as bare text like a suggestion (`chat.send`, through
  `commandIn(chat.commands, text)`): pending attachments and picked elements stay in the composer.
- Whether a server accepts its stored key is `securityKeys.unlocked(profile)`, recorded only by
  answers that prove it (`judgeKey`, the project tree's `unlocked`): a read-only database also
  answers 403. Screens derive their lock from it and reload what they listed with another key.
- `field-auto` with the `platform/fieldSizing.ts` polyfill and `keepCaretInView`: test the
  composer before touching it.
- The service worker (`public/sw.js`) caches nothing; it exists so Chrome offers the install.
- The app shrinks by `--keyboard` while the keyboard is up. The chat background reaches under it and
  under `--safe-bottom` (`behind-keyboard`, the pair of `above-keyboard`), so its size never changes,
  and under the status bar (`behind-status-bar`).

## Android

- `src-tauri/gen/android/` **is committed source**; `src-tauri/.taurignore` keeps `tauri dev`
  from rebuilding on its changes.
- The manifest opens only `.ccpack` (a VIEW ending in `.ccpack`, and `application/octet-stream`
  from Files by Google). Samsung's My Files needs a `*/*` filter, so packs from it use Import
  pack.
- `MainActivity` deletes `app_webview/variations_seed*` before the WebView starts, or layers paint
  black while dragging a selection.
- The chat's sockets are native (`BackgroundLink.kt`, OkHttp, 20 s ping). A failure without a
  response on a host that showed life within two pings (`LinkPulse`, beaten by messages and
  download chunks) reopens once, silently. `chatSocket` keeps a stale socket while
  `transfers.flowingTo` sees a transfer to that server. Never raise the deadlines.
- The list socket raises a notification only for a session `publishWatchedSessions` handed over
  (`AndroidLink.watched`): the chats open in a tab, and only the locked project's while one is
  locked. `notifier` applies the same lock on the web and the desktop.
- `setOnReceiveContentListener` takes no MIME type starting with `*`: it kills the app on launch.
- The WebView gets only its window's first focus gain (the `onWindowFocusChanged` override in the
  class extension): Chromium 157+ drops the focused field on any later focus change and loses the
  keyboard.
- Android brings an app back from the background only from a visible activity, so a screenshot goes
  through the transparent `ScreenShotActivity`, which also reopens the bubble
  (`setAutoExpandBubble` needs the app in front).
- `MainActivity` is `stateUnchanged|adjustResize`, so the keyboard comes back with the app. `layout`
  blurs the field only when the keyboard closes with the page visible, and ignores insets that shrink
  the keyboard while the page is hidden with a field focused.
- Keyboard images reach the composer through `PastedContent.inputConnection`, injected into the
  generated `RustWebView.kt` from `WRY_RUSTWEBVIEW_CLASS_EXTENSION` in `client/.cargo/config.toml`
  (both cargo runs need it). Check the compiled class with `dexdump`, never the generated file.

```bash
NDK_HOME="<sdk>/ndk/<version>" npm run tauri android build -- --debug --apk --target aarch64
adb install -r src-tauri/gen/android/app/build/outputs/apk/universal/debug/app-universal-debug.apk
adb logcat -b crash -d
```

## Build

```bash
npm run check     # contract types from the backend, then svelte-check: 0 errors, 0 warnings
npm run dev       # vite on :1420
npm run build
npm run tauri dev | build
```

`svelte-check` runs on TypeScript 7 (`typescript`), which reads `.svelte` files through
`@sveltejs/ts-content-mapper` (`contentMappers` in `tsconfig.json`); `--incremental` drops the
output of deleted components. Vite ignores `src-tauri` and takes `index.html` as its only entry
(`optimizeDeps.entries`).

## Conventions

1. **Backend is the source of truth**; mirror its event shapes verbatim.
2. **No comments.** `<!-- svelte-ignore … -->` is a directive and stays.
3. User-facing text comes from the i18n files, in each catalog's own terms; Spanish is neutral.
