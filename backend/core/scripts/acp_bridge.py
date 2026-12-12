import json
import os
import queue
import subprocess
import sys
import threading
import urllib.request

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

INITIALIZE = "initialize"
NEW = "session/new"
LOAD = "session/load"
RESUME = "session/resume"
FORK = "session/fork"
PROMPT = "session/prompt"
PERMISSION = "session/request_permission"
ELICIT = "elicitation/create"
UPDATE = "session/update"
INFO_UPDATE = "session_info_update"
SESSION_CALLS = (NEW, LOAD, RESUME, FORK)
REFUSED = -32600
HOOK_TIMEOUT = 5

with open(sys.argv[1], encoding="utf-8") as source:
    spec = json.load(source)

if len(sys.argv) > 2:
    login = spec["login"]
    sys.exit(subprocess.run([*login["argv"], *sys.argv[2:]], env={**os.environ, **login["env"]}).returncode)

agent = connect(spec["link"], max_size=None)

lock = threading.Lock()
to_client = threading.Lock()
to_agent = threading.Lock()
reports: queue.Queue = queue.Queue()
state = {"target": spec["session"], "current": None, "caps": {}, "holding": None}
pending: dict = {}
asking: set = set()
held: list = []


def write(stream, guard, line: bytes) -> None:
    with guard:
        stream.write(line.rstrip(b"\r\n") + b"\n")
        stream.flush()


def encode(message: dict) -> bytes:
    return json.dumps(message, separators=(",", ":")).encode("utf-8")


def to_client_line(line: bytes) -> None:
    write(sys.stdout.buffer, to_client, line)


def to_agent_line(line: bytes) -> None:
    with to_agent:
        agent.send(line.rstrip(b"\r\n").decode("utf-8"))


def parse(line: bytes):
    try:
        message = json.loads(line)
    except ValueError:
        return None
    return message if isinstance(message, dict) else None


def tell(**fields) -> None:
    with lock:
        reports.put({**fields, "session": state["current"]})


def report() -> None:
    while True:
        body = encode(reports.get())
        request = urllib.request.Request(spec["hook"], data=body, headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(request, timeout=HOOK_TIMEOUT).read()
        except OSError:
            pass


def context(params: dict, method: str) -> dict:
    with lock:
        caps = state["caps"]
    served = spec["mcp"]["http" if (caps.get("mcpCapabilities") or {}).get("http") else "stdio"]
    servers = [server for server in params.get("mcpServers") or [] if server.get("name") != served["name"]]
    added = {"mcpServers": [*servers, served]}
    if spec["system"] and (caps.get("sessionCapabilities") or {}).get("systemPrompt") is not None and "systemPrompt" not in params:
        added["systemPrompt"] = {"mode": "append", "content": [{"type": "text", "text": spec["system"]}]}
    meta = spec["meta"].get("_meta")
    if meta and method != NEW:
        added["_meta"] = {**(params.get("_meta") or {}), **meta}
    return {**params, **added}


def refuse(rid) -> None:
    to_client_line(encode({"jsonrpc": "2.0", "id": rid, "error": {"code": REFUSED, "message": spec["kept"]}}))


def adopt(session: str) -> None:
    with lock:
        state["current"] = session
    tell()


def opening() -> str | None:
    with lock:
        caps = state["caps"]
    if caps.get("loadSession"):
        return LOAD
    return RESUME if (caps.get("sessionCapabilities") or {}).get("resume") is not None else None


def session_call(message: dict, method: str, rid, params: dict) -> None:
    with lock:
        current, target = state["current"], state["target"]
    if method == NEW and current is None and target and (reopen := opening()):
        with lock:
            pending[rid] = (reopen, target, message)
            state["holding"] = target
        params = {key: value for key, value in params.items() if key != "sessionId"}
        to_agent_line(encode({"jsonrpc": "2.0", "id": rid, "method": reopen, "params": context({**params, "sessionId": target}, reopen)}))
        return
    sid = params.get("sessionId")
    fresh = method == NEW and current is None
    if fresh or (method in (LOAD, RESUME) and (sid == current or (current is None and sid == target))):
        with lock:
            pending[rid] = (method, sid, None)
        to_agent_line(encode({**message, "params": context(params, method)}))
        return
    refuse(rid)


def from_client() -> None:
    for line in sys.stdin.buffer:
        message = parse(line)
        if message is None:
            to_agent_line(line)
            continue
        method, rid = message.get("method"), message.get("id")
        if method is None:
            with lock:
                answered = rid in asking
                asking.discard(rid)
            if answered:
                tell(activity="working")
            to_agent_line(line)
            continue
        params = message.get("params") or {}
        if rid is not None and method in SESSION_CALLS:
            session_call(message, method, rid, params)
            continue
        if rid is not None and method == INITIALIZE:
            with lock:
                pending[rid] = (INITIALIZE, None, None)
        elif rid is not None and method == PROMPT:
            with lock:
                ours = params.get("sessionId") == state["current"]
                if ours:
                    pending[rid] = (PROMPT, None, None)
            if ours:
                tell(activity="working")
        to_agent_line(line)
    agent.close()


def answered(entry: tuple, message: dict, rid) -> bool:
    kind, sid, original = entry
    result = message.get("result") if isinstance(message.get("result"), dict) else {}
    if kind == INITIALIZE:
        with lock:
            state["caps"] = result.get("agentCapabilities") or {}
        return False
    if kind == PROMPT:
        tell(activity="persistent", changed=True)
        return False
    if kind == NEW:
        if result.get("sessionId"):
            adopt(str(result["sessionId"]))
        return False
    if original is None:
        if "error" not in message and sid:
            adopt(sid)
        return False
    with lock:
        waiting = list(held)
        held.clear()
        state["holding"] = None
    if "error" in message:
        with lock:
            state["target"] = None
            pending[rid] = (NEW, None, None)
        params = {key: value for key, value in (original.get("params") or {}).items() if key != "sessionId"}
        to_agent_line(encode({**original, "params": context(params, NEW)}))
        return True
    to_client_line(encode({"jsonrpc": "2.0", "id": rid, "result": {**result, "sessionId": sid}}))
    for line in waiting:
        to_client_line(line)
    adopt(sid)
    return True


def from_agent() -> None:
    for text in agent:
        line = text.encode("utf-8") if isinstance(text, str) else text
        message = parse(line)
        if message is None:
            to_client_line(line)
            continue
        method, rid = message.get("method"), message.get("id")
        if method is None and rid is not None:
            with lock:
                entry = pending.pop(rid, None)
            if entry is not None and answered(entry, message, rid):
                continue
            to_client_line(line)
            continue
        if method is not None and rid is not None:
            if method in (PERMISSION, ELICIT):
                with lock:
                    asking.add(rid)
                tell(activity="waiting", awaiting="permission" if method == PERMISSION else "question")
            to_client_line(line)
            continue
        params = message.get("params") or {}
        with lock:
            hold = state["holding"] is not None and params.get("sessionId") == state["holding"]
            if hold:
                held.append(line)
        if hold:
            continue
        if method == UPDATE and (params.get("update") or {}).get("sessionUpdate") == INFO_UPDATE:
            tell(changed=True)
        to_client_line(line)


threading.Thread(target=report, daemon=True).start()
threading.Thread(target=from_client, daemon=True).start()
try:
    from_agent()
except ConnectionClosed:
    pass
