# CLAUDE.md — client (Svelte + Tauri)

Desktop, web and Android from one Svelte 5 + Tauri 3 codebase, against the backend contract.
Assets and the web build are named `cconnect-tauri`.

```
src/
├── App.svelte              # routes, window-level keydown / drag guards
├── app.css                 # global rules + keyframes
└── lib/
    ├── app/                # navigation, screens and their layers
    ├── contract/           # event types generated from the backend
    ├── data/               # models, settings, format helpers, time, previewKind
    ├── design/             # tokens.css, themes, fonts, backgrounds, packs/
    ├── i18n/               # one JSON per locale
    ├── markdown/           # the Markdown renderer and its cconnect blocks
    ├── platform/           # layout, desktop, appWindow, the Android bridge
    ├── screens/            # one folder per screen
    ├── services/           # backend clients
    └── ui/                 # the shared toolkit
src-tauri/                  # Rust side + gen/android (committed)
```

## Rules

- **Svelte 5 runes only**, with attachments (`{@attach}`) for what touches a node. What one reads as it mounts
  runs it again when it changes: `untrack` what should not.
- **Reuse the toolkit** (`ui/`) and the shared helpers (`data/time.ts`, `data/format.ts`,
  `EnvironmentSlots`, `Redial` in `services/socket.ts`, `KeyedStates` for lists kept per environment and
  stored key). Never fork a variant.
- **There is no twMerge.** Two conflicting utilities both land in `class` and CSS order picks; resolve
  with a prop or a conditional, never by appending a class.
- Menus, tooltips, dialogs and popovers are **bits-ui**. Menus open with `align="start"` and
  `layout.menuPadding`. On touch a `MenuSub` drills down in place (`ui/menuDrill.svelte.ts`). A menu many
  rows share is one `ContextMenu` opened with `show(anchor, item)`.
- Every modal `Dialog.Content` has a `Dialog.Overlay` and `preventBodyPointerEvents={false}`, or bits-ui
  restyles the whole page on each open and close.
- A dialog that switches or filters its content is `CompactDialog fullHeight` and keeps the previous list
  while the next one loads; `CenteredProgress` only on its first load.
- `AppTopBar` clips its row of controls: a search field goes in its `search` slot. `FindBar` is the one find bar,
  for the window and the terminal.
- Every string goes through `t()`. `en.json` is the base and the fallback. Plurals are uppercase CLDR
  suffixes; every catalog has every key the base has plus its language's extra forms, a language without
  inflection repeats `_OTHER` under `_ONE`, and outside English every form carries `{1}`. Parts of a line
  are put together with `joined()`, never with a separator inside a text.
- `platformName()` says which build runs (`"web"` outside Tauri); anything that depends on the OS asks
  `systemName()`.
- Svelte reruns a derived that a component reads while it is destroyed, with the old values, and keeps that
  run's dependencies. A shared derived reads all its inputs before branching, or it stops updating.
- What needs the server declares it (`needsServer`, `serverStatus.allows` elsewhere) and turns off while it
  is away, never hidden.
- Never mount an icon or a tooltip per row: icons go through `ui/CachedIcon` (Markdown's through
  `ui/markdownIcons.ts`) and every tooltip is the window's one (`ui/windowTips.svelte.ts`).
- Durations come from `ui/motion.ts`, and the end of a motion from `motionOver`, never from a timer as long
  as the CSS. Waiting for a paint is `afterPaint`.

## Controls and gestures

- `app.css` gives every `button`, `summary`, `[role=tab]` and `[role=button]` its radius, focus ring and
  selection: never set them on one control. The ring shows only while moving with the keyboard
  (`ui/keyboardFocus.ts`).
- A row that is pressed and holds other buttons is a `Pressable` with `leading` or `trailing`, never a
  button inside another.
- Dragging and holding come from `ui/pointerGestures.ts` (`trackDrag`, `holdPress`), and so does ignoring
  the click that ends a gesture (`swallowClick`, `swallowPress`).
- An element that drags sideways by itself declares `OWN_SWIPE` (`ui/swipe.ts`).
- `hasFiles(event)` gates every drag handler, or dragging text raises the file overlay.
- An action has one shortcut in `platform/shortcuts.svelte.ts`, with a `scope` for each place it works in.

## Navigation (`app/`)

- One click of Back or Forward is one visible step. Every history write goes through
  `app/historyLedger.ts` (`navigation.push` / `replace`, `dismissStack`), never `history` directly, and only
  `navigation` listens to `popstate`; the rest signs up with `navigation.onLanding`.
- What has something to close before leaving registers with `navigation.intercept`, which answers live
  whether there is.
- The mouse's side buttons live in `platform/sideButtons.ts` alone.
- On mobile a screen over another is a `ScreenLayer` or a `ScreenStack`, never another `fixed inset-0`.
  Screens change at once, with no animation.

## Pixel grid and scrollbars (`app.css`)

- Scroll positions land on whole **device** pixels, so only what scrolls has to measure a whole number of
  them: `.scroll-rows > *` rounds the chat's rows and `.snap-x` the pagers, to `--px-grid`. Never round a
  piece on its own.
- Measure at a real scale (`--force-device-scale-factor`); CDP's emulated scale lies.
- A vertical scroller is `.rounded-viewport`, whose one CSS rule knows whether there is something to scroll.
  A horizontal one uses `hscrollbar`; a grid of two axes keeps the native bars.

## Packs (`design/packs/`)

The built-in packs and the format are the backend's: the build globs `backend/core/packs/**`, `opened.rs`
compiles the schema in, and `design/packs/reader.ts` must validate exactly as
`backend/services/pack_format.py`. Pack icons and previews go through `services/imageCache`; Shared, project
files and chat media never do.

## Chat scroller (`screens/chat/ChatScroller.svelte`)

One component owns the viewport for `MessageList` and `SidePanel`, with an exported API.

- `follow` sticks to the end; the `ResizeObserver` re-pins to it, or to `pendingTop` while a hold is in
  place. `ownTop` tells our scroll writes from the user's.
- Long block heads use native `position: sticky`, stacked by `stickyHeads`. Nothing above a chat's heads may
  create a containing block for fixed elements (transform, filter, contain).
- Which blocks are open is a `BlockExpansion` owned by the chat state, never a prop the list writes into. A
  head opens through `toggleBlock(id, expansion)`, and anything that grows goes through `grow`, which keeps
  the end pinned when it was there.
- `MessageList` mounts all its rows in the frame that shows the chat; the previous chat stays on screen until
  then. `content-visibility: auto` is not usable there.
- History pages in on scroll but never across a compaction: past it only **Earlier messages** loads
  (`loadEarlier`).
- `#transcriptOwner` names the session whose transcript `messages` holds. Never load a transcript over a
  replay (`#recoverTranscript`). One read again keeps the rows on screen (`inPlaceOf`).
- The composer's ↑/↓ history keeps no list of its own: it is the server's `earlier_prompts`, the messages on
  screen and the queue. Send is `aria-disabled`, never `disabled`, which gets no `contextmenu`.
- A command, typed or picked, goes out as bare text (`chat.send`): pending attachments stay in the composer.

## Windows (`platform/appWindow.ts`)

The main window and the Companion each run the whole app: a Tauri window on the desktop, an iframe in Document
PiP on the web, `CompanionActivity` in an Android bubble.

- `appWindow.ts` alone knows which one it is. The rest asks `can`, never the window's name.
- They sync through `platform/storage.ts`, a reactive mirror of localStorage: read with `store.get` inside a
  derived and write with `store.set`, with no copy of your own. What belongs to one window goes in
  `windowStore`, or is a setting marked `perWindow`.
- A view the Companion offers is listed in `COMPANION_VIEWS`. A window that only helps another is an entry of
  `HELPERS` in `main.ts` and a label in window-state's denylist.

## Panels (`screens/chat/panes.svelte.ts`)

Chat and Agents sit in either panel with their own tabs; tools are single-instance and swap. A view added to
`DEFAULT_PANE_BAR` also lands in customized bars (`withNewDefaults`). `contextRole` gives a tool its
environment, terminal folder and project. The right pane sets the compact `--page-inset`
(`COMPACT_INSET_CLASS`); a view that expands with `fixed inset-0` inside it puts the full one back
(`FULL_INSET_CLASS`).

`TabOpeners` (`data/tabOpeners.ts`) alone decides where a new tab goes and which one shows when a tab closes.

## Settings and locked panels

- `services/settingsApi.ts` is the one place that reads and writes the server's settings: `SettingsSnapshot`
  comes from `parseSettings`, a dialog returns a `SettingsPatch` in camelCase, and `toWire` names it for the
  server.
- Databases, Devices and Connections keep the server's state per environment and stored key, and every change
  goes through a `KeyGate`. Whether a server accepts its key is `securityKeys.unlocked(profile)`, recorded
  only by answers that prove it (`judgeKey`).
- A database object and a project file share one slot (`app/viewer.svelte.ts`).
- `db_query` / `db_execute` rows draw with `QueryBlock` under the `ToolUse` mod site. `DataGrid` selects cells
  only where a row does not open on click.
- `DeviceScreen` paints with `ui/framePainter` like the server browser; touches go out in the video's pixels.
  Files of a device or a host are `SharedScreen` with another `FileStore`, which turns off only what that
  place cannot do.

## Mods (`screens/mods/`)

`ModSurface` (one per chat) holds the snapshot, `ModSite` measures a site and asks for its tree, `ModTree`
draws it, `ModInline` wraps a row even without mods, and `ModClient` runs a client module in a watched worker.

- The cell is `modGrid.gridOf`, stretched so a row fills its box; `ModFit` zooms only a tree drawn for the
  current columns (`drawnFor`). One render in flight per site.
- Every `Text` is `min-w-0`, as Yoga lays out an Ink row. Text uses the interface font; monospace only for art
  (`monoRun`), with box-drawing glyphs as SVG masks (`ruleAxes`).
- A site's padding is derived, not measured in an effect, and the band asks for fewer columns instead of
  wrapping.
- `ready` calls `rebind()`, not `reset()`: the snapshot applies at `attached`, and the conversation publishes
  once its renders are answered (`whenDrawn`).

## Chat backgrounds (`screens/chat/backdrop.svelte.ts`)

- The window has one theme, owned by one chat (`owner` in `ChatScreen`, published in `windowBackdrop`). Only
  `ChatScreen` draws backdrops, the veil and the bands.
- A mod's look (`$.theme.set`) applies while the surface is attached and the chat background is **Claude**
  (`MOD_BACKGROUND`). `lookCssOf` builds its palette; a look without colors for its mode uses CConnect's
  default theme, never the person's.
- Over a backdrop `glassRemapStyle` swaps the surface and outline tokens for their `-glass` versions. A block
  paints its tint once: its head and a `CodeBlock`'s `pre` paint none.
- No blur and no `backdrop-filter`: either repaints with the art on every frame. An expanded block's sticky
  head is opaque and carries a still of what is behind it (`HeadVeil`).
- Hand-written CSS names `--c-…`, never `--color-…`. Android's WebView paints `color-mix(…, transparent)`
  dark: use `withAlpha`.

## Browser (`screens/browser/`)

- **This device** (`deviceBrowser.svelte.ts`) drives native webviews through `deviceEngine.browserCall`
  (`browser.rs`, or `Browser.kt` on Android), placed over the panel. On Windows the app's region is carved
  around it (`browserLayer.ts`); elsewhere the page hides while something covers it. Back and Forward ask the
  engine (`reach`, `travel`), because Tauri's `go_back` always fails.
- **Server** (`services/browserSocket.ts`): the backend's Chromium, running only while `watch`ed.
- Every download goes to Transfers with the page's cookies. A POST is never asked for again, and a `data:` URL
  is decoded in the app, since its CSP refuses to fetch it.
- The ad blocker (`shield.rs`) answers per request on Windows and Android and compiles to content-blocking
  rules on macOS and Linux; local and tailnet hosts are never blocked.

## Server files (`services/mediaSource.ts`, `services/pageSource.ts`)

- `fetchFile` is the one way to read a served file. `fileHeaders` gives credentials only to a URL its
  environment serves (`servedBy`).
- Video, audio, large images and PDFs go through `serveFile`: in the apps a loopback server (`media.rs`)
  forwards range requests, one port per file because Chromium allows six connections per origin. A custom
  protocol cannot do it on Android, which allows cleartext only to `127.0.0.1`.
- HTML goes through `ui/PageFrame.svelte` and the server's `/api/pages`, on its own origin; the apps fall back
  to the `preview` protocol (`preview.rs`). A frame never leaves a browser error page in view nor adds to the
  window's history (`backend/core/scripts/page_frame.js`). A page of the web is a link, never a frame.
- `tauri dev` applies no CSP: check CSP in a build.
- A file linked before it exists waits on its shared folder (`services/sharedArrival.svelte.ts`).
- Rust's requests and sockets go through `network.rs`, which trusts what the system trusts and never
  takes the server's headers to another origin (`fetch`). The app's own local servers are `loopback.rs`.

## What a file opens as (`data/previewKind.ts`, `screens/shared/`)

- `previewKind.ts` tells a file by its name and `data/fileContents.ts` by its first bytes, only when the name
  leaves it open. A file that does not open is an `UnshownFile`, one that is not there a `MissingFile`.
- The preview's bar knows a document only through `DocumentTools`: each viewer attaches a `DocumentHandle`.
- `client/engines.ts` carries the heavy libraries (`@silurus/ooxml` and its two add-ons, mermaid, the document
  fonts) as files of the packaged app, which `engines.rs` serves from `127.0.0.1` because a worker starts from
  no other address. Import them with a literal `import("…")`, which is what the build rewrites, and keep the
  three `@silurus` packages on the same exact version.
- The Office viewer is adjusted once open, through members it keeps private (`officeEngine.ts`,
  `officePages.ts`). After an update open a Word, a PowerPoint and an Excel and pinch them: the types only
  check the first level.
- pdf.js's `PDFViewer` renders every PDF except the wide desktop's full preview, which keeps the system viewer.
  Never override `--scale-round-x`, and keep its renderer worker (`rendererSrc`) off, or pages blank during a
  resize.
- A book's page reaches its frame only through `sealedPage`: no scripts, no handlers and a policy of its own
  before anything else in the page.
- The password of a document or a PDF never leaves the device; an archive's goes through
  `services/lockedArchives.ts`. `passwordPrompt` is the one dialog that asks; closing it leaves `UnlockView`.

## Media player (`ui/MediaPlayer.svelte`)

- Every audio and video plays in `MediaPlayer`; no native `controls`. `playedSrc` plays a file as it is, or
  converted by the server when the webview cannot, and the controls show once it proves it plays (`proven`).
- On touch, `pointerleave` fires on every lift, before the `click`, so leaving only hides the controls for a
  mouse.
- A chat player hands its position over when it expands (`handOff`). A gallery's neighbouring audio slides mount
  their player too (`active={false}`), so the seek bar never drops out mid-swipe.
- Full screen is the frame itself: `platform/fullscreen.svelte.ts` feeds `defaultPortalTo`, so every portal
  lands inside it.
- `ZoomPane` anchors at the pointer, pans unclamped and captures the pointer only past `TOUCH_SLOP`, so a tap
  on what is zoomed still reaches it.
- The system's media controls go through `platform/nowPlaying.ts`: the player that started last owns them.
  Android shows a Media3 notification (`Media.kt`); elsewhere `navigator.mediaSession` is enough.

## Links, Markdown and QR

- Every install link goes through `data/installRequest.ts` and ends in `InstallDialog`. The bundler registers
  the scheme, so `tauri dev` cannot test it.
- An external link opens with `openWebLink`, which asks first. `MarkdownText` handles only the links it owns
  (`linkOwner`); a component whose DOM brings its own declares `OWN_LINKS`. `holdStrayLink` stops the rest.
- `MarkdownText` takes a `flavor`: `chat` renders no HTML; `note` and `document` render GitHub's allowed HTML,
  cleaned by `markdown/githubHtml.ts`. Formulas, emoji and front matter load their library the first time a text
  needs it (`LazyLibrary`).
- Every QR the app draws is `ui/QrCode`. The environment code is written and read in `data/qrPayload.ts`, the
  same JSON the server command prints; the security key goes in only when the person includes it.

## Android

- `src-tauri/gen/android/` **is committed source**; `src-tauri/.taurignore` keeps `tauri dev` from rebuilding on
  its changes.
- Every object Android and the web share is declared in `platform/window.d.ts`. What Android sends (a share, a
  link, a chat to open) arrives through `onNativeCall`. A bridge that **returns** data goes through
  `addWebMessageListener` and answers only the main frame: any page in a frame can call an
  `addJavascriptInterface`.
- `layout` publishes the keyboard's height as `--keyboard`: from `AndroidInsets` in the app, from
  `visualViewport` in browsers. The app shrinks by it, and the chat background reaches under it
  (`behind-keyboard`, the pair of `above-keyboard`), so its size never changes.
- `MainActivity` is `stateUnchanged|adjustResize`, so the keyboard comes back with the app. `layout` blurs the
  field only when the keyboard closes with the page visible.
- The WebView gets only its window's first focus gain, and keyboard images reach the composer through
  `PastedContent.inputConnection`: both are injected from `WRY_RUSTWEBVIEW_CLASS_EXTENSION` in
  `client/.cargo/config.toml`, so check the compiled class, never the generated file.
- `MainActivity.onWebViewHistoryChanged` stays empty, or Tauri's own Back handler wins over ours. It also deletes
  `app_webview/variations_seed*` before the WebView starts, or layers paint black while dragging a selection.
- The chat's sockets are native (`BackgroundLink.kt`, OkHttp). A failure without a response on a host that showed
  life within two pings (`LinkPulse`) reopens once, silently. Never raise the deadlines.
- The list socket raises a notification only for a session `publishWatchedSessions` handed over.
- `setOnReceiveContentListener` takes no MIME type starting with `*`: it kills the app on launch.
- Android brings an app back from the background only from a visible activity, so a screenshot goes through the
  transparent `ScreenShotActivity`.
- `client/licenses.ts` gathers the licenses of what the build ships. An Android library without an entry in
  `ANDROID_LICENSES` stops the build.
- Test gestures with real touches (`adb shell input tap`): a scripted click does not reach the Back handler.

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

`svelte-check` runs on TypeScript 7, which reads `.svelte` files through `@sveltejs/ts-content-mapper`
(`contentMappers` in `tsconfig.json`). The service worker (`public/sw.js`) caches nothing: it exists so Chrome
offers the install. Tauri and its plugins are pinned to exact versions, in `package.json`
and in `Cargo.toml`: they move together.

## Conventions

1. **Backend is the source of truth**; mirror its event shapes verbatim.
2. **No comments.** `<!-- svelte-ignore … -->` is a directive and stays.
3. User-facing text comes from the i18n files, in each catalog's own terms; Spanish is neutral.
