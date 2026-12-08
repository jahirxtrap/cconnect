"""Shells on the machine running the backend, for the clients that can show them."""

from mcps.definition import Definition, reply
from services import terminal

CAPABILITY = "terminal"
GROUP = "terminal"
GROUP_SUMMARY = "Open shells on the user's machine, run commands in them and read what they print."

READ = "terminal_read"
MANAGE = "terminal_manage"
OPEN = "open"
RUN = "run"
CLOSE = "close"
ACTIONS = [OPEN, RUN, CLOSE]

DEFAULT_TAIL = 4000

TERMINAL_READ = Definition(
    READ,
    "The terminals open on the user's machine, or what one of them shows. Without id it lists them, with the"
    " directory each one runs in and whether it is busy; with id it answers what that terminal shows right now,"
    " escape sequences already stripped. Call it to check on something started earlier, to see why it failed or"
    " to find the id of a terminal the user opened.",
    {
        "type": "object",
        "properties": {
            "id": {"type": "string", "description": "The terminal to read. Left out, the list of terminals."},
            "limit": {"type": "integer", "description": f"With id: characters from the end. {DEFAULT_TAIL} by default."},
        },
    },
)

TERMINAL_MANAGE = Definition(
    MANAGE,
    "Open a shell on the user's machine, type into one or close it. open leaves it running in their terminal panel"
    " for anything that should outlive this turn: a dev server, a build that takes minutes, a watcher; it returns"
    f" right away with an id, and a command given to it starts at once. run types a command into an open terminal"
    f" and presses enter, returning as soon as it is sent. Read what they print later with {READ}. close stops a"
    " terminal and what runs in it: only the ones you opened, unless the user asks for one of theirs. For a command"
    " you need the result of now, use Bash instead.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ACTIONS},
            "id": {"type": "string", "description": f"run and close: the terminal, from open or {READ}."},
            "command": {"type": "string", "description": "open and run: the line to type, sent as if the user typed it."},
            "cwd": {"type": "string", "description": "open: the directory it starts in. The chat's folder when left out."},
            "title": {"type": "string", "description": "open: the name on its tab. The folder name when left out."},
        },
        "required": ["action"],
    },
)


def needs_key(name: str, args: dict) -> bool:
    return name.startswith(f"{CAPABILITY}_")


def _describe(meta: dict) -> str:
    state = "busy" if meta["busy"] else "idle" if meta["alive"] else "exited"
    return f"{meta['id']}  {meta['title']}  {meta['cwd']}  {state}"


def _typed(term: terminal.Terminal, command: str) -> None:
    term.write(f"{command}\r".encode("utf-8"))


def make_tools(context: dict) -> list:
    if CAPABILITY not in (context.get("capabilities") or ()):
        return []

    session_info = context.get("session_info")
    emit = context.get("emit")

    @TERMINAL_READ
    async def terminal_read(args):
        if not args.get("id"):
            rows = terminal.listing()
            return reply("\n".join(_describe(row) for row in rows) or "No terminals are open.")
        term = terminal.get(args["id"])
        if term is None:
            return reply("That terminal is not open.")
        limit = args.get("limit")
        body = term.tail(limit if isinstance(limit, int) and limit > 0 else DEFAULT_TAIL)
        return reply(body or "Nothing has been printed yet.")

    async def open_terminal(args: dict) -> dict:
        chat_cwd = (session_info() or {}).get("cwd") if session_info else None
        try:
            created = terminal.create(cwd=[args.get("cwd"), chat_cwd], title=args.get("title"))
        except (ValueError, OSError) as exc:
            return reply(f"Could not open a terminal: {exc}")
        if emit is not None:
            await emit({"type": "terminal_opened", **created})
        started = ""
        if args.get("command"):
            term = terminal.get(created["id"])
            if term is not None:
                _typed(term, args["command"])
                started = f" and started the command; read it with {READ}"
        return reply(f"Opened {created['id']} running {created['shell']} in {created['cwd']}{started}.")

    def run_in(args: dict) -> dict:
        term = terminal.get(args.get("id") or "")
        if term is None:
            return reply("That terminal is not open.")
        if not term.alive:
            return reply("That terminal has exited.")
        if not args.get("command"):
            return reply("run needs the command to type.")
        _typed(term, args["command"])
        return reply(f"Sent. Read the output with {READ}.")

    @TERMINAL_MANAGE
    async def terminal_manage(args):
        action = args.get("action")
        if action == OPEN:
            return await open_terminal(args)
        if action == RUN:
            return run_in(args)
        if action == CLOSE:
            return reply("Closed." if terminal.close(args.get("id") or "") else "That terminal is not open.")
        return reply(f"action is {', '.join(ACTIONS)}.")

    return [terminal_read, terminal_manage]
