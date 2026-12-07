The backend runs local or public, and public has two providers.

## Local HTTP (no auth)

```bash
cconnect
```

- Backend listens on `:8723`, no auth.
- **From the same machine** — the desktop app, or a browser on the PC — use
  `http://localhost:8723`. Nothing else to install.
- **From another device**, both it and the PC need **Tailscale**, signed into the
  same account: connect to the PC's tailnet IP (`100.x.x.x`) shown in the
  Tailscale app, e.g. `http://100.x.x.x:8723`. No funnel needed. Tailscale is how
  your phone reaches the PC here, not something the backend itself requires.

## Tailnet HTTPS (no token, never leaves your tailnet)

```bash
cconnect expose tailnet
```

The machine answers at `https://<machine>.<tailnet>.ts.net` with a real
certificate — reachable only from devices signed into your tailnet, never from
the internet. No token: the tailnet is the gate, the same as the local mode. It is
what the web app needs to reach a backend on your tailnet. `Ctrl+C` (or
`cconnect stop`) closes the address.

**Requirement:** Tailscale installed and signed in. HTTPS certificates must be on for
the tailnet, which is the same switch Funnel needs.

## Public HTTPS (token-gated, exposes the PC over the internet)

```bash
cconnect expose tailscale
```

It publishes the backend at `https://<hostname>.<tailnet>.ts.net` through a
Tailscale Funnel and prints the public URL, the token and a **QR** the app scans
to fill in the connection. The token is generated the first time and kept for the
next runs, and every request needs it. `Ctrl+C` (or `cconnect stop`) closes the
funnel.

**Requirement (PC only):** Tailscale installed, signed in, and **Funnel
enabled for this node** in the tailnet ACL. Your device needs only an internet
connection — no Tailscale required.

## Public HTTPS behind your own proxy

```bash
cconnect expose caddy --public-host cc.example.com
```

Same result as the funnel — public URL, token, QR — but the HTTPS comes from a
reverse proxy you already run instead of Tailscale. Natural fit for a VPS, which
has a public IP and doesn't need a tunnel to be reachable, and for serving more
than one backend from the same machine: each hostname routes to its own port and
keeps its own token. With Caddy that's the whole config:

```
cc.example.com { reverse_proxy 127.0.0.1:8723 }
```

The certificate is Let's Encrypt's, so any name that resolves to the machine
works — your own domain, a free `duckdns.org` subdomain, or nothing at all:
**omit `--public-host` and the backend derives `<user>-<public-ip>.sslip.io`**,
a name sslip.io resolves straight back to that address with no registration. Set
`PUBLIC_HOSTNAME` in `~/.cconnect/data/config/.env` to avoid repeating the flag.

CConnect never starts or stops the proxy, so the hostname has to be one your
proxy actually serves; it warns before printing the QR when the name doesn't
reach this machine. Behind NAT, pass a hostname yourself.

## Detached (leave it running over SSH)

```bash
cconnect expose tailscale --detach
cconnect stop
```

Meant for a VPS you reach over SSH: `--detach` prints the URL, token and QR as
usual, then hands the terminal back and keeps the server running in its own
process — closing the session (or the terminal) no longer takes it down. Output
goes to `~/.cconnect/data/logs/detached.log`, the funnel stays up, and `cconnect stop`
shuts both down. It survives the terminal, not a reboot.

If a server is already running in another terminal, `--detach` moves it to the
background, and the apps reconnect on their own.
