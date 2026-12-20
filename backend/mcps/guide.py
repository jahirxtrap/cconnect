from dataclasses import replace

from mcps.definition import Definition, reply
from services import claude_runtime

TOOL = "guide"

OPENINGS = {
    "install": "Read install before offering the user an MCP server, plugin, marketplace, skill,"
    " ACP agent or pack: the app installs them from cards in your reply, so offer cards instead of"
    " setup steps.",
    "mods": "Read mods before writing a mod: it says what this app adds for them.",
}

TOPICS = {
    "install": "the install cards a reply carries",
    "mods": "what this app adds for mods",
}

GUIDE = Definition(
    TOOL,
    "The formats this app reads that you need only now and then.",
    {
        "type": "object",
        "properties": {"topic": {"type": "string"}},
        "required": ["topic"],
    },
    guide=True,
    configurable=False,
)


def make_tools(context: dict) -> list:
    offered = list(claude_runtime.on_demand_guides(list(context.get("capabilities") or ())))
    if not offered:
        return []
    session_info = context.get("session_info")
    definition = replace(
        GUIDE,
        description=" ".join([GUIDE.description, *(OPENINGS[topic] for topic in offered)]),
        schema={
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "enum": offered,
                    "description": "; ".join(f"{topic}: {TOPICS[topic]}" for topic in offered),
                },
            },
            "required": ["topic"],
        },
    )

    @definition
    async def guide(args):
        topic = args.get("topic")
        if topic not in offered:
            return reply(f"topic is {' or '.join(offered)}.")
        cwd = (session_info() or {}).get("cwd") if session_info else None
        return reply(claude_runtime.guide_text(topic, cwd))

    return [guide]
