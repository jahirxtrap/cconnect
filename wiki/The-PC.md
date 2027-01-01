## Watch the PC

The **Monitor** screen shows what the machine is doing while Claude works:
CPU, GPU and memory as live graphs (VRAM too when the card has memory of its
own), storage per disk, and a device card — OS with its
brand icon, hostname, uptime, CPU/GPU models. If the machine runs on a battery —
a laptop, or a phone hosting the backend — its charge shows there too, with the
time left when the system reports it. When the system warns that the battery
is low or critical, the app paints its edges orange or red and notifies you;
**Notifications** in the Device settings can also tell you when the server is
unplugged. Switch between resources, processes,
server and network, change servers right from the top bar, and **restart the
backend remotely** — one confirmation, the server relaunches itself and the app
reconnects on its own.

### Processes

A **Processes** tab lists what CConnect runs on the machine — the server, each
chat with everything it launched (its Claude process, MCP servers, Bash commands
and quick chat, each with its own memory), the ACP agents, the terminals, the
browser and the emulators started from Devices — with their CPU and memory, plus
the GPU and VRAM of those that use the graphics card, under cards of how much of
the machine is CConnect's. With a project locked, it lists
that project's. Chats, agents, terminals, the browser and emulators stop from
there after a confirmation; a terminal and an emulator also ask for the security
key.

### Server

A **Server** tab gives an overview of the backend itself: its version, with the
same update check as Settings, how long it has been running, how it is served
(local, tailnet, Tailscale or a reverse proxy) with its public address, the
Claude Code and Agent SDK versions it uses, the devices connected to it right now
with their app version, address and when they joined, and its logs. `cconnect
clients` prints the same list of devices in a terminal.

### Network

A **Network** tab manages the PC's connection from wherever you are: whether it
really has internet (a captive portal counts as no), live upload/download, every
interface with the one carrying traffic marked, the Wi-Fi networks in range with
their signal, and an on-demand **speed test**.

You can also act on it — join another Wi-Fi network, turn the radio off, and on
Linux bring a wired interface up or down. A change that would leave the machine
without internet is undone on its own, so a wrong move can't strand you. The tab
is there on Windows and Linux.

## Browser

The browser panel opens pages in two places, and a button at the start of its
tabs switches between them:

- **This device**: the desktop app and Android browse with the system's own
  browser engine, so scrolling, video and signing in work as in any browser.
- **Server**: a Chrome or Edge installed on the machine hosting the backend,
  streamed to the panel, so it reaches that machine's `localhost` and a page
  that needs your session there stays logged in. It is the only side the web
  app has.

Both carry tabs with the site's icon, back and forward, a reload and a home
button. Home is a start page of CConnect's with a search box and your
favorites, which you add from ⋮ or from the **+** on that page with the name and
address you choose, and edit or delete from the tile itself.

⋮ beside the address holds the rest: **Viewport** loads the page as a phone or a
tablet, or on Android as the mobile or the desktop site; **Zoom** is remembered
per site, with Ctrl + / − / 0 on the desktop; and from there you pick an element
for the chat, attach a screenshot of the page, open it outside CConnect, copy its
link or add it to your favorites. On Android, pulling down from the top reloads
the page.

A right click on a link or a picture, or a long press on a phone, opens a menu
on both sides: open it in a new tab, copy the link or the picture, **Save** it to
your downloads, **Save as** somewhere you pick, or share it; on a picture that
is also a link, **Save image** and **Save link** tell them apart. Everything you
download goes to Transfers with the file's own name, also files a page makes
itself and forms that answer with a file: this device saves it itself, and the
server hands it straight to the device you are using without keeping a copy.
On Android, **This device** can't save what a form answers; it shows as failed
in Transfers.

This device's browser has an ad blocker built in and on by default; the shield
inside the address bar turns it off for a site. **Clear site data** and **Clear
browsing data** are under ⋮. **Browser** in the Device settings picks the
blocking lists, sets a proxy and clears the browsing data.

Claude reaches the server side through tools to open a page, read it and take a
screenshot, so it can check its own work on a site instead of guessing; they are
there while the panel is enabled in Settings → Tools, and you can take the mouse
and the keyboard back at any moment.

## Terminal

A terminal opens beside the chat and in its folder, in a panel you can drag as
wide as you need:
shells on the machine running the backend, each in its own tab, and the server's SSH
hosts, listed in its ⋮ menu beside **Manage hosts**, which opens Connections. They run
on the server rather than in the app, so closing it — or
opening the same backend from your phone — finds them where you left them. A terminal open on several devices takes the
size of the one you used last, and **Search** in its ⋮ menu, or `Ctrl Shift F`,
finds text in its output.

**SSH client**, in the drawer of the desktop and Android apps, connects from the device
itself to the hosts it keeps, with no server in between.

Getting in takes the key the server prints on every start (`SECURITY_KEY`,
replaced with `cconnect key --rotate`). It is the only gate, so
treat it as a password to the machine. The same key decides whether Claude may
open a shell and run a command in it, which you can also turn off from
Settings → Tools, whether the project explorer shows the files git ignores
and lets you commit them, and whether **Packs** can delete a pack from the
server.

## Connections

**Connections**, beside Devices in the side panel, gathers how the server reaches
other machines. Everything saved on the server sits behind the security key, like the
terminal. Tap a section's title to fold it; each device remembers which ones you keep open.

- **Tailscale**: the machines of the server's tailnet, which of them run CConnect and
  which are already among your environments. Their menu adds one as an SSH host or as
  an environment.
- **VPN**: WireGuard VPNs the server joins through wireproxy, which it downloads the
  first time. Only the SSH hosts that go through one and Claude's commands use them: the
  server's own network and the app's connection never change. The system's own VPNs are
  listed, read only.
- **SSH hosts**: saved on the server. Each signs in with a password or with one of the
  server's SSH keys, can go through a VPN, and is one Claude may use when you allow it;
  opening a host starts its terminal in the panel, run by the server. **Files**, in its
  menu, opens what the host holds in the same file manager as the shared folder, to
  preview, search, upload, save, move, copy, rename and delete, and **Save to Shared**
  copies a file into the `hosts` folder. A host whose key changed asks before trusting
  the new one. The hosts the apps keep on the device stay in the drawer's **SSH client**.
- **SSH keys**: created on the server or imported, pasted or from a file on the server,
  and their private half stays there. Copy the public key to the host's
  `~/.ssh/authorized_keys`.
- **Tunnels**: the ports open on the server for a database connection or by Claude,
  and, in the apps, the server's ports you opened on this device with **Open server
  port**, so a dev server running on the server opens in your own browser.
- **Ports**: what your chats, your agents and the terminals of that machine have
  listening, with the chat that started it. Tapping one opens it on your device, also when
  the server is another machine, and its menu opens a tunnel to the internet or stops the
  program. In the web app that takes being on the server's own machine; from another one,
  open a tunnel. Docker containers and what an editor's Run button starts are not listed:
  open those by their number.
- **Open tunnel to the internet**, in the same **+** menu, gives a web port of the
  server an `https` address anyone who has it can visit, with nothing to sign up for,
  through cloudflared, which the server downloads the first time. The tunnel comes
  back by itself when the connection drops and closes when you stop it or the server
  does; each one you open gets a new address. It reaches a dev server as `localhost`,
  so Vite and the like accept it. Server-sent events arrive all at once instead of one
  by one, a limit of Cloudflare's free tunnels. The ports CConnect uses itself are
  refused: reaching it from outside is what [[Run modes]] are for.

With the key, Claude lists them (`connection_list`), runs commands on one host or on
several at once (`ssh_run`), copies files and folders between the server and a host
(`ssh_copy`) and adds hosts, keys, VPNs and tunnels (`connection_manage`). A command that
takes long goes on in the background, and Claude hears when it ends. A copy replaces
nothing that is already there unless Claude says so, and names what it left out. On a host
that runs CConnect too, Claude writes to its chats, or opens one there, with files if
needed (`chat_send`); both servers have to be up to date.
