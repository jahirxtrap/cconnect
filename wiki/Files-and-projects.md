## Shared

The shared folder is a full file manager. Browse `~/.cconnect/data/shared/` from
the app: upload files (with per-file progress you can cancel), create folders,
rename, sort by name/date/type/size, and long-press (or right-click on desktop)
to multi-select — then move, copy, share, delete, save to Downloads or, with
**Save as**, all of them to one folder you pick, mention
the files in the chat, or copy a file's PC path. Open a file to preview it —
images with zoom, video, audio, PDF, office documents, ebooks, SVG,
Markdown, source code and any other text, HTML and database files — and delete it
right from the preview if it's no longer needed. A gallery, a PDF, a document, a
presentation and a comic tell where you are and how many there are in the bar.
Renaming a file takes its whole name and asks before its extension changes, and one
that is damaged, no longer there, too large or of a kind CConnect does not show says so.

What a file is comes from its name, and from its first bytes when the name leaves
it open: a `.ts` opens as a video or as TypeScript, and a file without extension as
the image or the document it holds. Text shows right whether it was saved as UTF-8,
UTF-16 or the old Windows encoding.

**Archives** open like folders: ZIP, 7z, RAR, TAR and what else 7-Zip reads, with a
file inside previewed without extracting anything. One with a password shows what it
holds, unless its names are encrypted too, and asks for it once, when you open or
extract something. **Compress** makes ZIP, 7z, RAR, `.tar.gz`, `.tar.xz` and `.tar.zst`,
with a password for ZIP and 7z.

**Images** open whatever wrote them: besides the usual formats, a phone's HEIC, a
camera's raw files, JPEG XL, TIFF, PSD, EXR, HDR, JPEG 2000 and many more. The wheel or
a pinch zooms, and dragging moves what you enlarged.

**Office documents** — Word, Excel and PowerPoint, their old `.doc`, `.xls` and
`.ppt`, OpenDocument and RTF — are drawn page by page, sheet by sheet and slide by
slide, with nothing sent anywhere. The magnifier searches the whole document, the
menu, Ctrl and the wheel or a pinch change its size around the point you are at, as
in a PDF, the text can be selected and the links work. **Contents** goes to any heading
of a Word document, and a spreadsheet whose formulas were saved without their results,
like the ones a script writes, shows them calculated. When a page of a Word document or
a PDF is wider than the rest, such as one in landscape, zooming out goes on until it fits
whole. One protected with a password asks for it, with **Unlock** to be asked again if
you closed the dialog, and so does a PDF; an old `.doc`, `.xls` or `.ppt` says it has one
and opens in another app.

**Markdown** draws tables, task lists, footnotes, alerts, folded details, emoji,
formulas (`$…$`, `$$…$$` and `math` blocks) and Mermaid diagrams, here, in the notes
and in the chat. A formula or a diagram with a mistake shows as it was written, a link
to another file opens it in CConnect, and the data at the top of a document shows as a
table.

**Ebooks** — EPUB, Kindle's MOBI and AZW3, FB2 and comics in CBZ — open in a
reader of their own: turn pages with the arrows, the wheel or a swipe, go to a
chapter from the contents, search the book and pick the size of the text. Each one
opens where you left it. A book never runs scripts nor reaches the network.

Video and audio play in CConnect's own player, the same in the preview, the
gallery and the chat: seek, volume, playback speed and full screen, and a video
zooms like an image. The bar shows the time under the pointer. What a chat plays goes on
as you enlarge it, go back or switch to another tab, with a speaker on the tab it plays
in to pause it, and in the Android app a video plays on with the phone locked, like
audio. What the app cannot decode — AVI, WMV, MPEG, FLV, WMA, AIFF and others, or an MKV
with AC3 or DTS sound — the server converts while it plays, only the stretch you are
watching, so it starts at once and jumps to any point without converting the whole file.
An audio file shows its
cover, title and artist. A playlist plays its tracks one after another, and
expanding it opens them as a gallery. One thing plays at a time: starting another
pauses it, also in another window. What plays also shows in the system's
media controls — a notification on Android, the media flyout on Windows, the
player of Linux and macOS — to pause, seek or skip without opening CConnect; on
Android a page playing in the browser shows there too, and tapping the
notification takes you to what is playing. **Information**, first in the
preview's menu, lists what the file itself records: an image's dimensions and
camera, the codecs, duration and tags of audio and video, a PDF's pages and
document properties.

**Open files**, in Settings → Interface, chooses where a file opens: **Full screen**,
the default, **Over the panel** you opened it from, or **To the side**, in the other
panel, so you can watch a file while Claude rewrites it — it reloads on its own when
it changes on disk. **View**, in a file's menu, picks one of the three for that time,
the middle mouse button or Ctrl and a click (⌘ on a Mac) opens it to the side, also from
the terminal, and the viewer's buttons move it to the
other panel, take it to full screen and bring it back. The setting also covers the files Claude links in the chat, the project's and
the tables of a database. On a phone everything opens full screen.

Each project keeps its own folder inside it: what you upload from a chat and what
Claude writes for you land there, so with a project pinned you see that project's
files and nothing else. The three-dot menu filters what to show by kind: images,
video, documents, code, archives and the rest, and **Hidden files** there shows the ones
whose name starts with a dot, also in a phone's storage and on an SSH host.

Its `temp` folder deletes what lands in it on its own, for mockups, captures and
whatever is only worth keeping a while; Claude keeps those there too. Each item
shows when it goes, **Change when it's deleted** in its menu sets another time or
a date, and **Settings for temp** in the folder's menu picks how long new items
last: one, seven, fifteen or thirty days. A folder in `temp` goes whole, with
everything inside: within it, a line under the path says when, and opens the same
dialog to change it.

It works in both directions: drop a file into `~/.cconnect/data/shared/` on the PC — or
just ask Claude to write one there — and you get it as a card in the chat, to open
or save. On the desktop files also drag in, from your computer or from Transfers, onto
a chat, Shared, a device or an SSH host.

## Project files

The side panel also browses the project of the chat beside it, or another you
pick. Search the tree by typing a few letters of any path, and open a file
read-only while Claude edits it. Git colours the tree — added, modified,
untracked — and inside a file the change is painted on the numbered lines
themselves, with buttons to walk from one to the next. A toggle folds the tree down to
only what changed. An archive opens in the tree like a folder, and a file inside
it previews without extracting anything. Hold a file or a folder in the tree, or
right-click it, for its menu: a file opens, saves, shares or gets referenced in
Shared, and both mention their full path in the chat or copy it. **Reference in
Shared** asks for a name and leaves, in that project's files in Shared, a reference that
opens the original with its latest changes instead of a copy; **References**, in the
three-dot menu there, shows or hides them. What git
ignores stays hidden until you unlock it with the security key.

With that changed view open, a bar at the bottom carries the branch, how far
ahead or behind it is, and everything a commit takes: tick the files that go in,
write the message — or have Claude write it from what you marked, following a
prompt of your own kept in the Claude screen — choose the author among the
identities the repository knows, amend the last commit, and pull or push. The
same bar opens the branch's history. Every repository under the project is
listed, not only the one at its root, and the changes of all of them show as they happen.

Throwing away the changes of what you ticked, pushing a branch that has no
remote yet, and forcing a push are each one confirmation away. All of it takes
the security key.

## Databases

The Databases panel keeps connections to over fifty engines: SQLite, PostgreSQL,
MySQL, MariaDB, SQL Server, Oracle and DuckDB, the databases that speak their
protocol (CockroachDB, YugabyteDB, TiDB, Redshift and more), the warehouses
(Snowflake, BigQuery, Databricks, ClickHouse, Athena, Trino) and the rest of
SQLAlchemy's dialects. **Custom** takes any URL SQLAlchemy understands, with the
pip packages its driver needs. A file database takes its path on the server; the
others take a host, a port, the database, a user and **Parameters**, the options
its URL carries (one `key=value` per line, such as Snowflake's warehouse), and
reach it through an SSH tunnel when only another machine can. The password stays
on the server. **Test connection** checks it before you save, and **Read only**
never writes and hides the row editor.

Each engine needs its driver on the server. The plug in the panel's header, or
**Databases** in the Server settings, lists the drivers and installs or
uninstalls one with a tap; a connection whose driver is missing offers the
install right there.

The tree opens a connection into its SQL console and its schemas, tables and
views, the way an IDE does. A PostgreSQL or SQL Server connection that names no
database lists every database the user can open. A table opens like a file, where
**Open files** says. Rows come in a paged grid; a column header sorts by it, and
a WHERE bar filters with any condition the database understands. **Structure**
shows the columns with their types, defaults and comments, the foreign keys, the
indexes and a view's definition. A row opens in a form with a field per column,
and buttons to duplicate or delete it; the add button fills a new one.

The console runs one statement or several separated by semicolons, with Ctrl +
Enter (⌘ + Enter on a Mac). A query shows its rows and how long it took; anything
else shows the rows it changed. **Open SQL console** on a query Claude ran opens
it with that query, and in the schema Claude named when it named one.

Every row of the tree has a menu, held down, right-clicked or from its ⋮. A
database or a schema exports as SQL in the database's own dialect. A table
exports the same way, with its filter and order, or to CSV, and **Query in
console** opens the console with its `SELECT` written. A query exports to CSV
from the console. The file lands in the `databases` folder of the locked
project, or of the shared folder when none is locked, and downloads like any
other. Triggers, functions and permissions stay out of a dump.

A database file opens the same tree in the preview of the shared folder and of
Project files, without saving a connection: SQLite (`.db`, `.sqlite`, `.sqlite3`,
`.db3`, `.s3db`, `.sl3`, `.sqlitedb`, `.sdb`, GeoPackage `.gpkg` and MBTiles
`.mbtiles`) and DuckDB (`.duckdb`, `.ddb`).

On a public server the security key opens the panel the way it opens the
terminal. A database file in the shared folder opens without it; writing to it
still takes the key.

Claude gets the same panel as tools in turns sent with the key: it looks inside
the connections, runs queries and SQL that writes, manages connections and
drivers, opens a database file and exports to the shared folder. Each query shows
in the chat as a block with the connection, its SQL and what each statement did,
and a table it touched opens in Databases from there.

## Devices

The Devices panel lists the Android devices the server reaches with adb: phones
and tablets plugged in over USB with debugging on, the ones paired over Wi‑Fi, and
the emulators of the machine's Android SDK. It needs no setup when the machine
already has adb; otherwise **Install** downloads what it needs.

**Pair device** offers the two ways Android has under Developer options →
Wireless debugging: a QR code the phone scans, when the phone and the server share
a network, or the IP address, port and six-digit code of *Pair device with
pairing code*, which also works through Tailscale with the phone's tailnet
address. **Address** connects a device already paired that the server cannot find
by itself. Devices you have used are remembered under **Saved** by their name,
however they connected, where you can rename them, connect them again or forget them;
tapping one the server does not see asks for its address, with the last one filled in.

Tapping a connected device shows its screen live: touch and drag, type with the
keyboard, scroll with the wheel, and the row under the picture gives Back, Home,
Recents, Power and the volume keys. The menu rotates the device, installs an APK
from the server's files or from this device, opens its logcat, turns the screen
off and on, and disconnects a Wi‑Fi device or shuts an emulator down; the camera
takes a screenshot, saved in the `devices` folder of the locked project, or of the
shared folder when none is locked. Emulators start from their row, and their menu duplicates
one: a temporary copy is deleted when it shuts down, the other keeps its changes
until you delete it. **Create emulator**, in the **+** menu, makes a new one from
an Android version the server already has, from Google's catalog, which it
downloads, or from an image file of yours. A device a chat is working with shows **In use** and that
chat's name, also when Claude drives it with adb from a command.

**Files**, in the menu of an Android, opens its storage in the same file manager as
the shared folder, to preview, upload, save, move, copy, rename and delete, and
**Save to Shared** copies a file into the `devices` folder with its progress under
Transfers. With an SD card or a USB drive in the phone it opens on the list of
units, with the room each has left, and files move and copy from one to another.
Some phones keep USB drives to themselves: the drive then shows **Allow**, which
changes that Android setting — the phone's storage disconnects for a few seconds,
so an app using it may close — and **Allow USB drives**, under ⋮, puts it back.

An **iPhone** plugged into the server appears in the same list. The first time,
unlock it and tap **Trust**, and turn on Developer Mode under Settings → Privacy
& Security; on Windows the server also needs Apple Devices from the Microsoft
Store. CConnect installs a control on the iPhone, signed with your Apple
developer account: add an **App Store Connect key** (its `.p8` file, with the
Admin role) and CConnect signs it, installs it and renews it before it expires.
Tapping the iPhone shows its screen live with touch, Home, Power and the volume
keys; the menu takes a screenshot, installs an IPA and opens the system log.
**Allow network connections** offers it to other CConnect servers, which add it
by that address under **Pair device** or **Address**, the same as an Android.

On a public server the panel opens with the security key, like Databases, and
Claude gets the same devices as tools in turns sent with it, Android and iPhone
alike: it lists them, reads what a screen holds without a screenshot, takes one,
reads logcat, taps an element by its text or id and types, several steps in one go,
installs an APK or an IPA, and pairs, connects, renames, forgets, creates, starts and
stops them.

## Notes

A built-in Markdown editor keeps as many notes as you need, shown as a list or
as cards and searchable across all of them. A bar formats as you write (tasks you
tick, bullets, headings, bold, code) with undo and redo, the preview renders the
note as Markdown, and any of them can be duplicated, saved or shared as a file.
