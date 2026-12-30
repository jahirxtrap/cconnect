## Install

```bash
curl -fsSL https://cconnect.dev/install.sh | sh     # macOS, Linux, WSL
```

```powershell
irm https://cconnect.dev/install.ps1 | iex          # Windows PowerShell
```

It installs [uv](https://docs.astral.sh/uv/) if it is missing, brings the Python the
server needs and leaves the `cconnect` command on your PATH, in an environment of its
own. Its data — settings, accounts, the shared folder and the trash — lives in
`~/.cconnect/data`; the conversations stay with the Claude CLI, in `~/.claude`. Running
it again updates the server.

On an Android phone the server runs from [Termux](https://termux.dev), or any
app that gives the phone a full Linux. In Termux, install a Debian with
`proot-distro` and run the Linux command inside it:

```bash
pkg install proot-distro
proot-distro install debian
proot-distro login debian
apt update && apt install -y curl
curl -fsSL https://cconnect.dev/install.sh | sh
```

Install Claude Code there as on any Linux, then run `cconnect`. Your other
devices reach the phone at its address on the network or the tailnet, and
`termux-wake-lock` keeps Android from stopping Termux while it serves.

On Linux, Claude Code 2.1.339 and later may not start with
`vm.overcommit_memory=2` or a data limit (`ulimit -d`) under 7 GB, settings some
VPS images ship with; chats then end as soon as they start. Set
`vm.overcommit_memory` back to 0 or 1, or lift the limit, for the user that runs
`cconnect`.

The apps for Windows, macOS, Linux and Android are on the
[latest release](https://github.com/jahirxtrap/cconnect/releases/latest). None of the
installers is signed, so the first launch needs one extra step:
macOS says the developer is unidentified and lets you through from **System
Settings → Privacy & Security → Open anyway**, and Windows hides the button
behind **More info** in the SmartScreen notice. Only the first time.

## Commands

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
| `cconnect list` | The chats, or the `projects` or `accounts`; `--project` narrows it, `--json` for scripts |
| `cconnect send "Chat" "Message"` | Write to a chat, by its name or id, and print what it answers |

`cconnect send` starts the chat when it is closed. `--new --project <name or folder>`
opens one, `--account`, `--model`, `--effort` and `--permission-mode` pick what it runs
with, `--file` attaches a file, once for each, `--from` says who writes, `--no-wait`
returns at once and `-` in place of the message reads it from the input. When a name
fits several chats or projects it lists them with what each is about instead of guessing.

## Run the backend from the desktop app

The desktop app can start the backend for you. In Settings → Local server it
runs the installed `cconnect` command, found on its own or at a path you give.
Choose the mode — Local, Tailnet, Tailscale (a Funnel) or Caddy — and with
**Start on launch** on it launches the server when the app opens, showing its
status and, in public mode, the URL and token to connect with. Once the server
is up it adds itself to Environments as Local server. If a server is already
running, it leaves it alone.

## Connecting

Open Settings → Environments and add the server: on mobile, the button at the top
right of the dialog scans the QR `cconnect expose` prints and fills it in; on desktop,
paste the address and token by hand, or let the local server add itself. The
connection becomes active immediately and the chat reconnects.

An app can show that QR too: each environment's row has Show QR, and so does
the Local server dialog while the server is exposed. The security key stays out
of the code unless you turn on **Include security key** there: `cconnect key`
prints it and you type it where it is asked for, in the environment's own dialog,
or once under **Security key** in Settings → Server, which a public server lists
first. The row says whether the server accepts the key, and **Forget** removes
it from this device; the same key then opens the terminal, git, databases and
devices on that server.

Each environment can carry its own colour, which takes over the whole app while
it's the active one — a glance tells you whether you're driving your laptop or a
VPS. Leave it unset to keep the accent you picked in Settings, or set it to
dynamic so that environment follows the system colour.

Once you settle on one machine and one project, a **lock** pins them. Close the
padlock next to the active environment, or next to its working directory, and
every picker that would switch them goes quiet — the chat, Shared, Monitor and
the Claude screen show the current one as plain text instead of a menu. Each
environment keeps its own project lock, and the environments list itself stays
open, so there's always a way back.

## Web app

The desktop UI also runs in the browser at https://app.cconnect.dev/, with
nothing to install. It reaches a backend over HTTPS only, so it pairs with
`cconnect expose tailnet` for a backend only your tailnet can reach, with no
token to paste, or `cconnect expose tailscale` for the public Funnel, with its
token.

It can also be installed, and then it opens in its own window without the
browser bar: **Install app** in Settings → About on Chrome and Edge; on the
iPhone, the share button in Safari, then *Add to Home Screen*.
