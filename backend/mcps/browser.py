"""The browser panel on the user's machine, for the clients that can show it."""

import base64
from typing import Optional

from mcps.definition import Definition, reply
from services import browser, settings_store
from services.work_claims import BROWSER, claims

CAPABILITY = "browser"
GROUP = "browser"
GROUP_SUMMARY = "Open pages in the browser panel the user is watching, and read what is on it."

SETTING = "browser_view"
DEFAULT_TEXT_LIMIT = 8000

BROWSER_OPEN = Definition(
    "browser_open",
    "Open a URL in the browser panel the user is watching. Use it to put a page in front of"
    " them — documentation, a preview of what you just built, a dashboard, a sign-in they"
    " finish themselves — not to scrape it. Each chat works in a tab of its own: a new one opens"
    " beside the others while another chat is working in the tab in front.",
    {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "Page to open. https:// is assumed when no scheme is given."},
            "new_tab": {"type": "boolean", "description": "Open beside the current page instead of replacing it."},
        },
        "required": ["url"],
    },
)

BROWSER_SCREENSHOT = Definition(
    "browser_screenshot",
    "A picture of what this chat's tab of the browser panel shows right now. Use it when the layout matters:"
    " checking a design, confirming a page rendered, seeing why something looks wrong."
    " For reading text, browser_read costs far less.",
    standalone=True,
)

BROWSER_READ = Definition(
    "browser_read",
    "The visible text of this chat's page in the browser panel. Prefer it over a screenshot whenever"
    " you need the content rather than the look.",
    {
        "type": "object",
        "properties": {
            "limit": {"type": "integer", "description": f"Characters to return. {DEFAULT_TEXT_LIMIT} by default."},
        },
    },
)


async def _blocked() -> Optional[dict]:
    if browser.executable() is None:
        return reply("There is no browser installed on the machine running CConnect.")
    if not browser.session.running and not await browser.ready_endpoint():
        return reply("The browser panel could not be started.")
    return None


def make_tools(context: dict) -> list:
    if CAPABILITY not in (context.get("capabilities") or ()):
        return []
    if not settings_store.get(SETTING):
        return []

    session_info = context.get("session_info")

    def chat() -> str:
        return ((session_info() or {}).get("session_id") if session_info else None) or ""

    async def chosen_tab(new_tab: bool) -> None:
        session, mine = browser.session, chat()
        tab = session.tab_of(mine)
        if new_tab or claims.holders(BROWSER, tab, mine):
            tab = await session.open_tab()
        elif tab != session.active_tab:
            await session.switch_tab(tab)
        if tab:
            session.give_tab(mine, tab)
            claims.take(BROWSER, tab, mine)

    @BROWSER_OPEN
    async def browser_open(args):
        blocked = await _blocked()
        if blocked:
            return blocked
        try:
            await chosen_tab(bool(args.get("new_tab")))
            await browser.session.navigate(str(args["url"]))
            loaded = await browser.session.await_load()
        except (RuntimeError, OSError) as exc:
            return reply(f"The page could not be opened: {exc}")
        state = browser.session.status()
        where = f"{state['title']} ({state['url']})" if state["title"] else state["url"] or str(args["url"])
        if not loaded:
            return reply(f"{where} is open in the user's browser panel and still loading.")
        return reply(f"{where} is open in the user's browser panel.")

    @BROWSER_SCREENSHOT
    async def browser_screenshot(args):
        blocked = await _blocked()
        if blocked:
            return blocked
        frame = await browser.session.shot(browser.session.tab_of(chat()))
        if not frame:
            return reply("The browser panel has nothing to show yet.")
        return {
            "content": [
                {
                    "type": "image",
                    "data": base64.b64encode(frame).decode("ascii"),
                    "mimeType": "image/jpeg",
                }
            ]
        }

    @BROWSER_READ
    async def browser_read(args):
        blocked = await _blocked()
        if blocked:
            return blocked
        try:
            body = await browser.session.text(browser.session.tab_of(chat()))
        except (RuntimeError, OSError) as exc:
            return reply(f"The page could not be read: {exc}")
        limit = args.get("limit")
        size = limit if isinstance(limit, int) and limit > 0 else DEFAULT_TEXT_LIMIT
        return reply(body[:size] or "The page has no visible text.")

    return [browser_open, browser_screenshot, browser_read]
