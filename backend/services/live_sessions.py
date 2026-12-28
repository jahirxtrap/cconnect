"""In-memory live chat sessions decoupled from the WebSocket connection.

A ``LiveSession`` owns the running turn (its worker task), survives the socket
dropping, and lets a reconnecting socket re-attach. The connection becomes a
detachable transport; the work no longer dies with it.
"""

import asyncio
import collections
import json
import time
import uuid

from loguru import logger

from core.config import YOLO_MODE, cli_permission_mode, resolve_permission_mode
from services import (
    accounts,
    agent_connections,
    cli_info,
    control_requests,
    cross_messages,
    mcp_lazy,
    mods,
    notifications,
    peer_links,
    persistent_sessions,
    scheduled_prompts,
    settings_store,
    shell_commands,
    tool_props,
    usage,
    visibility,
)
from services import todos as todos_store
from services.api_errors import api_error
from services.event_rows import notice_hidden
from services.live_calls import LiveCalls
from services.questions import ALWAYS_OPTION, DENY_OPTION, PEER_DROP, PERMISSION_KIND, summarized, with_quick
from services.scheduled_close import ScheduledClose

OUTBOX_MAX = 5000

JOINED_KINDS = frozenset({"assistant_text", "thinking"})

STOP_GRACE = 15.0

SEND_NOW_STOPPED = "stopped"

PLUGIN_RELOAD = "reload-plugins"

SESSION_RELOAD = "reload-session"

RELOADS = {PLUGIN_RELOAD: "reload_plugins", "reload-skills": "reload_skills"}

RELOAD_COUNTS = {"plugins": "plugins", "commands": "commands", "agents": "agents", "mcp_servers": "mcpServers"}

AGENT_EVENTS = ("agent_state", "history")

PEER_KIND = "peer"

PEER_DELIVER = "deliver"

PEER_GONE = "gone"

_CLOSE = object()


def _in_terminal(session_id, agent):
    from services import chat_terminal

    return chat_terminal.holds(session_id, agent)


async def _out_of_terminal(session_id, agent):
    """Wait until the terminal holding a chat rests, then close it, which reopens the chat in the app."""
    from services import chat_terminal

    await chat_terminal.rested(session_id, agent)
    await chat_terminal.close_held(session_id, agent)


def _awaiting_of(payload):
    if payload.get("kind") != "component":
        return PERMISSION_KIND
    return "question" if payload.get("title_key") == "questions" else "component"


def _joinable(last, stamped):
    return (
        last["type"] == stamped["type"]
        and stamped["type"] in JOINED_KINDS
        and last.get("parent") == stamped.get("parent")
        and isinstance(last.get("text"), str)
        and isinstance(stamped.get("text"), str)
        and not last.get("label")
        and not stamped.get("label")
    )


class LiveSession:
    def __init__(self, channel, state):
        self.channel = channel
        self.state = state
        self.unlocked = False
        self._sinks = {}
        self._worker = None
        self._pending = {}
        self._held = {}
        self._seq = 0
        self._committed_seq = 0
        self._outbox = collections.deque()
        self._outbox_room = OUTBOX_MAX
        self._dropped_seq = 0
        self._joined = {}
        self._lock = asyncio.Lock()
        self._inbox = asyncio.Queue()
        self._queued = []
        self._inflight = []
        self._seen_ids = set()
        self._cancelled = set()
        self._unconsumed = 0
        self._result_seen = False
        self._compacting = False
        self._health = None
        self._background = {}
        self._owned = {}
        self._scheduled = []
        self._unplugged = set()
        self._runs = {}
        self._calls = LiveCalls()
        self._announced = object()
        self._published_id = None
        self._prompt_id = None
        self._prompt_text = ""
        self._transport = None
        self._stopping = False
        self._drained = asyncio.Event()
        self._settled = asyncio.Event()
        self._shell_folder = ""
        self._shell_stop = None
        self._prompts_screened = False
        self._resident = None
        self._aside = False
        self.adopter = None
        self.warmer = None
        self.resumer = None
        self.capabilities = None
        self._cooldown = None
        self.closing = None
        self._ending = False
        self._tail = None
        self._tail_wake = None
        self._tail_counts = {}
        self._tail_stamp = None
        self.shown_size = None
        self.shown_notices = set()
        self._mods = mods.Surface()
        self._mod_asks = {}
        self._mod_lock = asyncio.Lock()
        self._roster_lock = asyncio.Lock()
        self._turn_open = False
        self.turn_start = None
        self.turn_split = False
        self.agent = None
        self._takeover = None
        self.terminal_view = False
        self.used_at = time.monotonic()

    def bind_agent(self, agent):
        self.agent = agent
        agent.bind(self._emit, self._ask)

    async def open_agent(self, resume=None):
        if _in_terminal(resume, self.state.agent):
            return
        await registry.relieve(self.channel)
        await self.agent.open(resume)
        await registry.trim(self.channel)
        self.rest()

    def wake_agent(self):
        if self.agent is None or not self.agent.released or self.terminal_view:
            return
        if not _in_terminal(self.agent.session_id, self.state.agent):
            if not self.agent.rested:
                self.reopen_agent()
        elif self._takeover is None or self._takeover.done():
            self._takeover = asyncio.get_running_loop().create_task(_out_of_terminal(self.agent.session_id, self.state.agent))

    async def choose_option(self, option_id, value):
        await self.agent.choose(option_id, value)
        self.rest()

    def reopen_agent(self):
        """Bind the agent to this chat again and load its session, when a device shows it."""
        if self.agent is None or not self.attached or self.terminal_view:
            return
        self.agent.bind(self._emit, self._ask)
        asyncio.get_running_loop().create_task(self.open_agent(self.agent.session_id))

    @property
    def holds_process(self):
        return self.resident_alive or (self.agent is not None and self.agent.holding)

    @property
    def quick_replies(self):
        """Whether Claude answers a message queued behind a turn at once."""
        return (
            bool(settings_store.get("quick_reply"))
            and self.agent is None
            and not self.state.media
            and not self._prompts_screened
            and not accounts.provider_for(accounts.resolve(self.state.account))
        )

    @property
    def running(self):
        return self._worker is not None and not self._worker.done() and not self._ending

    @property
    def working(self):
        return self.running or bool(self._owned) or bool(self._background)

    @property
    def background_tasks(self):
        return list(self._background)

    @property
    def scheduled_tasks(self):
        """The prompts its running CLI keeps scheduled."""
        return self._scheduled

    @property
    def tasks_alive(self):
        """Whether a restart of its CLI would lose work: a background task, or a loop that sets its own pace."""
        return bool(self._background) or any(item["paced"] for item in self._scheduled)

    @property
    def keeps_process(self):
        return self.working or bool(self._scheduled)

    @property
    def attached(self):
        return len(self._sinks) > 0

    @property
    def stopping(self):
        return self._stopping

    @property
    def watched(self):
        if self.agent is None:
            return self.attached
        return any((prefs or {}).get("shown", True) for prefs in self._sinks.values())

    @property
    def has_replay(self):
        return any(stamped["seq"] > self._committed_seq for stamped in self._outbox)

    @property
    def activity(self):
        if self._pending:
            return "waiting"
        if self.running and self._aside:
            return "background"
        if self.running:
            if self._compacting:
                return "compacting"
            return "retrying" if self._health == "retrying" else "working"
        if self._health == "failed":
            return "failed"
        if self._background:
            return "background"
        return "persistent" if self.resident_alive or (self.agent is not None and self.agent.ready) else None

    @property
    def awaiting(self):
        return next((entry["awaiting"] for entry in reversed(self._pending.values())), None)

    @property
    def request(self):
        rid, entry = next(reversed(self._pending.items()), (None, None))
        if entry is None or not entry["payload"].get("summary"):
            return None
        options = [{"id": option["id"], "label": option.get("label")} for option in entry["payload"]["options"] if option["quick"]]
        return {"id": rid, "summary": entry["payload"]["summary"], "options": options}

    async def attach(self, sink, last_seq=0, since_committed=False, prefs=None):
        """Bind the socket and replay what it missed, then re-emit any still-pending
        permission prompt the client had already passed. ``since_committed`` is for a
        fresh client re-attaching by session id: it already loaded the committed
        transcript, so it only needs the in-progress turn (events after the last done)."""
        async with self._lock:
            self._sinks[sink] = prefs
            self.used_at = time.monotonic()
            floor = max(last_seq, self._committed_seq) if since_committed else last_seq
            await self._send_one(sink, self._calls_event())
            await self._send_one(sink, self._scheduled_event())
            replayed = set()
            for stamped in list(self._outbox):
                if stamped["seq"] > floor and not (since_committed and self._in_transcript(stamped)):
                    await self._send_one(sink, {**self._since(stamped, floor), "replay": True})
                    replayed.add(stamped["seq"])
            for entry in list(self._pending.values()):
                event = entry.get("event")
                if event is not None and event["seq"] not in replayed:
                    await self._send_one(sink, {**event, "replay": True})
            if self.running or self.resident_alive:
                for running in list(self._background.values()):
                    await self._send_one(sink, {**running, "channel": self.channel, "replay": True})
            await self._send_one(sink, self._mods_snapshot())
            await self._send_one(sink, self._activity_event(self.activity, self.resident_alive, self.awaiting))
            if self.agent is None:
                await self._send_one(sink, self._tail_event([]))
        if not self.running and not self._tailing and (since_committed or self.shown_size is None):
            self.read_to(self._transcript_size())
        self._watch_transcript()

    def read_to(self, size):
        """Take the transcript up to `size` as shown to whoever has the chat open."""
        self.shown_size = size

    def _transcript_size(self):
        from services import sessions as sessions_service

        sid, cwd = self.state.session_id, self.state.cwd
        return sessions_service.session_size(sessions_service.project_key_for(cwd), sid) if sid and cwd else None

    def covers(self, last_seq):
        return last_seq >= self._dropped_seq

    def _in_transcript(self, stamped):
        started = self._runs.get(stamped.get("parent"))
        return started is not None and started <= self._committed_seq

    def _since(self, stamped, floor):
        """A joined delta without the part a socket that saw up to `floor` already has."""
        bounds = self._joined.get(stamped["seq"])
        if not bounds or bounds[0][0] > floor:
            return stamped
        cut = max(end for seq, end in bounds if seq <= floor)
        return {**stamped, "text": stamped["text"][cut:]}

    def _keep(self, stamped):
        self._outbox.append(stamped)
        if len(self._outbox) <= self._outbox_room:
            return
        while len(self._outbox) > OUTBOX_MAX and self._outbox[0]["seq"] <= self._committed_seq:
            dropped = self._outbox.popleft()["seq"]
            self._dropped_seq = max(self._dropped_seq, dropped)
            self._joined.pop(dropped, None)
        if len(self._outbox) > OUTBOX_MAX:
            self._outbox = self._joined_outbox()
        self._outbox_room = max(OUTBOX_MAX, 2 * len(self._outbox))

    def _joined_outbox(self):
        """The outbox with each run of streamed text joined into one event that remembers where every part ended."""
        joined = collections.deque()
        for stamped in self._outbox:
            last = joined[-1] if joined else None
            if last is None or not _joinable(last, stamped):
                joined.append(stamped)
                continue
            head = self._joined.pop(last["seq"], [(last["seq"], len(last["text"]))])
            tail = self._joined.pop(stamped["seq"], [(stamped["seq"], len(stamped["text"]))])
            offset = len(last["text"])
            joined[-1] = {**stamped, "text": last["text"] + stamped["text"]}
            self._joined[stamped["seq"]] = [*head, *((seq, offset + end) for seq, end in tail)]
        return joined

    async def detach(self, sink):
        """Drop one socket. The worker keeps running — it is not cancelled,
        and pending permission waits are left intact. Other attached sockets keep
        receiving."""
        async with self._lock:
            self._sinks.pop(sink, None)
            self.used_at = time.monotonic()
        if not self._sinks:
            self._wake_tail()
        self._schedule_cooldown()

    @property
    def _tailing(self):
        return self._tail is not None and not self._tail.done()

    def _watch_transcript(self):
        if not self.resident_alive or self._tailing:
            return
        self._rebase_tail()
        self._tail = asyncio.create_task(self._tail_loop())

    def _rebase_tail(self):
        self._tail_counts = {}
        self._tail_stamp = None
        self.shown_notices = set()
        self._wake_tail()

    def _tail_groups(self):
        groups = {}
        for sink, holder in list(self._sinks.items()):
            prefs = (holder or {}).get("prefs") or visibility.defaults()
            groups.setdefault(json.dumps(prefs, sort_keys=True), (prefs, []))[1].append(sink)
        return groups

    def _wake_tail(self, written=None):
        if self._tail_wake is not None and (written is None or self.state.session_id in written):
            self._tail_wake.set()

    async def _tail_loop(self):
        from services import sessions as sessions_service
        from services.chat_list import hub

        self._tail_wake = asyncio.Event()
        self._tail_wake.set()
        unfollow = hub.follow_transcripts(self._wake_tail)
        try:
            while self._sinks and self.resident_alive:
                await self._tail_wake.wait()
                self._tail_wake.clear()
                if self.running or not self._sinks:
                    continue
                sid, cwd = self.state.session_id, self.state.cwd
                if not sid or not cwd:
                    continue
                project_key = sessions_service.project_key_for(cwd)
                stamp = sessions_service.transcript_stamp(project_key, sid)
                if stamp is None or stamp == self._tail_stamp:
                    continue
                seen, self._tail_stamp = self._tail_stamp, stamp
                earlier = sessions_service.turn_at(project_key, sid, seen[1]) if seen else None
                groups = self._tail_groups()
                known, read = dict(self._tail_counts), {}
                for key, (prefs, _sinks) in groups.items():
                    read[key] = await asyncio.to_thread(sessions_service.get_session_messages, project_key, sid, prefs, stamp=stamp)
                    if earlier and key not in known:
                        known[key] = await asyncio.to_thread(sessions_service.committed_index, read[key], prefs, earlier)
                if self.running:
                    continue
                self._tail_counts = {key: len(items) for key, items in read.items()}
                if not earlier:
                    continue
                self.read_to(stamp[1])
                told = [
                    (groups[key][1], [dict(item, index=index) for index, item in enumerate(items) if index >= known[key]])
                    for key, items in read.items()
                ]
                self.shown_notices.update(
                    item["text"] for _sinks, fresh in told for item in fresh if item.get("type") == "notification" and item.get("text")
                )
                if any(fresh for _sinks, fresh in told):
                    await self._tell(told)
        except asyncio.CancelledError:
            return
        finally:
            unfollow()
            self._tail_wake = None

    async def _tell(self, told):
        async with self._lock:
            self._number_tail()
            for sinks, fresh in told:
                for sink in sinks:
                    await self._send_one(sink, self._tail_event(fresh))

    def _number_tail(self):
        """Give rows only the transcript keeps their number, so who misses them reads the chat again."""
        self._seq += 1
        self._dropped_seq = self._seq

    def _tail_event(self, items):
        return {"type": "tail", "items": items, "seq": self._seq, "channel": self.channel}

    async def resident(self, keep=False):
        """The standing client this chat writes to, created on demand while the mode is on, or the running one with ``keep``."""
        if not persistent_sessions.enabled():
            await self.release_resident("persistent sessions turned off")
            return None
        self._cancel_cooldown()
        if keep and self.resident_alive:
            return self._resident
        if not self.resident_alive and await registry.relieve(self.channel):
            await self.release_resident("memory below the reserve")
            return None
        shape = persistent_sessions.shape_of(self.state.cwd, accounts.resolve(self.state.account), self.channel)
        self._resident = await persistent_sessions.pool.take(self.channel, shape)
        self._resident.listener = self._emit
        self._resident.answerer = self._mod_answer
        self._resident.changed = self._resident_changed
        self._resident.runner = self.run_background
        await registry.trim(self.channel)
        return self._resident

    @property
    def resident_alive(self):
        return self._resident is not None and self._resident.connected

    def _resident_changed(self):
        self._schedule(scheduled_prompts.resumed(self.state.session_id) if self.resident_alive else [])
        if not self.resident_alive:
            self._end_background()
            self._reassert_meta()
            self._wake_tail()
            for hold in list(self._held):
                asyncio.get_running_loop().create_task(self._settle_hold(hold, PEER_GONE))
        self._publish_activity(self.activity)

    async def answer_aside(self, question, history):
        """This chat's own CLI answering a question beside it, None without one or without an answer."""
        return await self._resident.answer_aside(question, history) if self.resident_alive else None

    async def rename(self, title):
        if self.resident_alive:
            await self._resident.request("rename_session", title=title, source="host")

    def _end_background(self):
        from services import sessions as sessions_service

        for owned in self._owned.values():
            owned.cancel()
        ended = list(self._background)
        self._background.clear()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        for tool_use_id in ended:
            loop.create_task(self._emit({"type": "agent_result", "id": tool_use_id, "status": sessions_service.TASK_STOPPED}))

    async def run_background(self, tool_use_id, description, work, summary):
        if not self.resident_alive or tool_use_id in self._owned:
            return False
        stamped = await self._emit({"type": "task_running", "id": tool_use_id, "description": description})
        self._runs[tool_use_id] = stamped["seq"]
        self._owned[tool_use_id] = asyncio.create_task(self._run_owned(tool_use_id, work, summary))
        return True

    async def _run_owned(self, tool_use_id, work, summary):
        from services import sessions as sessions_service

        started = time.monotonic()
        try:
            status, result = sessions_service.TASK_COMPLETED, await work(self._emit, self._ask)
        except asyncio.CancelledError:
            status, result = sessions_service.TASK_STOPPED, ""
        except Exception as exc:
            logger.debug(f"background task failed: {type(exc).__name__}: {exc}")
            status, result = sessions_service.TASK_FAILED, str(exc) or type(exc).__name__
        finally:
            self._owned.pop(tool_use_id, None)
            self._schedule_cooldown()
        if tool_use_id not in self._background:
            return
        duration_ms = int((time.monotonic() - started) * 1000)
        await self._emit({"type": "agent_result", "id": tool_use_id, "status": status, "duration_ms": duration_ms})
        notification = sessions_service.task_notification(tool_use_id, status, summary(status), result, duration_ms)
        if self.resident_alive and await self._resident.tell(notification) and not self.running and self.adopter is not None:
            await self.adopter()

    async def restart(self):
        if not self.resident_alive:
            report = {"command": SESSION_RELOAD, "resident": False}
        elif self.running or self.tasks_alive:
            self._resident.restart_pending = True
            report = {"command": SESSION_RELOAD, "resident": True, "pending": True}
        else:
            return await self._restart_now()
        await self._emit({"type": "reloaded", **report})
        return report

    async def _restart_now(self):
        await self._resident.close("restart requested")
        try:
            if self.warmer is not None:
                await self.warmer()
            report = {"command": SESSION_RELOAD, "resident": True}
        except Exception:
            report = {"command": SESSION_RELOAD, "resident": True, "failed": True}
        self._schedule_cooldown()
        await self._emit({"type": "reloaded", **report})
        return report

    def _restart_when_due(self):
        if self.resident_alive and self._resident.restart_pending and not self.running and not self.tasks_alive:
            self._resident.restart_pending = False
            asyncio.get_running_loop().create_task(self._restart_now())

    async def reload(self, command, hold=False):
        if command == SESSION_RELOAD:
            return await self.restart()
        subtype = RELOADS.get(command)
        if subtype is None:
            return None
        if not self.resident_alive:
            report = {"command": command, "resident": False}
        else:
            answer = await self._resident.reload(subtype, hold)
            if answer is not None and answer.get("held"):
                return {"held": True}
            if answer is None:
                report = {"command": command, "resident": True, "failed": True}
            else:
                if subtype == RELOADS[PLUGIN_RELOAD]:
                    await self._resident.prune_servers()
                counts = {name: len(answer[key]) for name, key in RELOAD_COUNTS.items() if isinstance(answer.get(key), list)}
                report = {"command": command, "resident": True, **counts, "errors": answer.get("error_count") or 0}
        await self._emit({"type": "reloaded", **report})
        return report

    def close_later(self, delay: float, stops_tasks: bool = False):
        """Let go of the process after the delay, as soon as the chat does nothing."""
        self.cancel_close()
        self.closing = ScheduledClose(delay, stops_tasks, self._close_when_free)

    def cancel_close(self) -> bool:
        closing, self.closing = self.closing, None
        if closing is not None:
            closing.cancel()
        return closing is not None

    def _close_when_free(self) -> bool:
        """Carry out a due close unless something keeps the chat busy; whether it did."""
        closing = self.closing
        if closing is None or not closing.due or self.running or self._queued or (self.working and not closing.stops_tasks):
            return False
        self.cancel_close()
        asyncio.get_running_loop().create_task(self.release_process("closed on request"))
        return True

    async def release_resident(self, reason: str):
        self._cancel_cooldown()
        self.cancel_close()
        self._resident = None
        self._schedule([])
        self._end_background()
        await persistent_sessions.pool.drop(self.channel, reason)
        self._publish_activity(self.activity)

    async def retire(self):
        from services import sessions as sessions_service

        await self.release_resident("chat retired")
        if self.agent is not None:
            await self.agent.release()
            return
        sessions_service.forget_pinned(self.state.session_id)

    def _cancel_cooldown(self):
        if self._cooldown is not None:
            self._cooldown.cancel()
            self._cooldown = None

    def rest(self):
        self._schedule_cooldown()

    def _schedule_cooldown(self):
        if not self.holds_process or self.watched or self.keeps_process:
            return
        self._cancel_cooldown()
        self._cooldown = asyncio.create_task(self._cooldown_after(persistent_sessions.grace()))

    async def _cooldown_after(self, delay):
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return
        self._cooldown = None
        if not self.watched and not self.keeps_process:
            await self.release_process("idle past the grace period")

    async def release_process(self, reason: str):
        """Let go of the process this chat holds: its persistent CLI, or its agent."""
        if self.agent is not None:
            self._cancel_cooldown()
            self.cancel_close()
            await self.agent.release(linger=False)
            self._publish_activity(self.activity)
            return
        await self.release_resident(reason)

    async def _emit(self, event):
        kind = event.get("type")
        if kind == "own_turn":
            if self.adopter is not None and not self.running:
                self._aside = bool(event.get("aside"))
                asyncio.create_task(self.adopter())
            return None
        if kind == "own_turn_main":
            if self._aside:
                self._aside = False
                self._publish_activity(self.activity)
            return None
        if kind == "loose_system":
            from services.claude_runtime import _system_events

            for loose in _system_events(event.get("subtype"), event.get("data")):
                await self._emit(loose)
            return None
        if kind == "background_tasks":
            alive = set(event.get("ids") or [])
            gone = [tool_use_id for tool_use_id, running in self._background.items() if running.get("task") and running["task"] not in alive]
            for tool_use_id in gone:
                await self._emit({"type": "agent_result", "id": tool_use_id, "status": None})
            return None
        if kind == "session_crons":
            self._schedule(scheduled_prompts.remember(self.state.session_id, scheduled_prompts.shown(event["crons"])))
            self._schedule_cooldown()
            return None
        if kind == "shell_cwd":
            self._shell_folder = event["cwd"]
            return None
        if kind == "peer_hold":
            self._peer_hold(event)
            return None
        if kind == "prompts_screened":
            if self._prompts_screened != event["screened"]:
                self._prompts_screened = event["screened"]
                self._publish_queue()
            return None
        if kind == "model_fallback":
            self.state.model = event["model"]
            self.state.chosen.add("model")
            await self.announce_generation()
            return None
        if kind == "commands":
            cli_info.refresh_later(self.state.account, shared=True)
            await self._send({**event, "channel": self.channel})
            return None
        if kind in AGENT_EVENTS:
            if event.get("session_id"):
                self.state.session_id = event["session_id"]
            await self._send({**event, "channel": self.channel})
            self._publish_activity(self.activity)
            return None
        if kind in mods.STATE_EVENTS:
            self._mods.apply(event)
            await self._send(self._mods_snapshot())
            return None
        if kind in mods.LIVE_EVENTS:
            await self._send({**event, "channel": self.channel})
            return None
        if kind == "tool_started":
            async with self._lock:
                if self._calls.started(event["id"]):
                    await self._send(self._calls_event())
            return None
        if kind == "rate_limit":
            usage.remember_windows(accounts.resolve(self.state.account), event.get("windows") or [])
        async with self._lock:
            if kind == "notice" and not self._turn_open:
                await self._send(self._loose_notice(event))
                return None
            self._seq += 1
            stamped = {**event, "seq": self._seq, "ts": event.get("ts") or int(time.time() * 1000), "channel": self.channel}
            waiting, partial = stamped.pop("waiting", False), stamped.pop("partial", False)
            if kind == "todos":
                todos_store.remember(self.state.session_id, event.get("items") or [])
            if kind != "command":
                self._keep(stamped)
            if kind in ("done", "interrupted"):
                self._committed_seq = self._seq
                self._turn_open = False
                self.turn_split = kind == "interrupted" and self.running
            elif not self.running:
                self._committed_seq = self._seq
            if not partial and self._calls.follow(event, waiting, self._background):
                await self._send(self._calls_event())
            await self._send(stamped)
        if kind == "interrupted":
            self._schedule(scheduled_prompts.past(self._scheduled, int(time.time() * 1000)))
        self._track(event)
        return stamped

    def _calls_event(self):
        return {**self._calls.event(), "channel": self.channel}

    def _scheduled_event(self):
        return {"type": "scheduled", "items": self._scheduled, "channel": self.channel}

    def _schedule(self, items):
        """Keep the prompts the CLI has scheduled now, telling the list and every socket when they changed."""
        if items == self._scheduled:
            return
        self._scheduled = items
        self._publish_activity(self.activity)
        try:
            asyncio.get_running_loop().create_task(self._send(self._scheduled_event()))
        except RuntimeError:
            return

    def _mods_snapshot(self):
        return {**self._mods.snapshot(), "channel": self.channel}

    async def forget_plugin(self, name):
        """Take a removed plugin off this chat, once the turn that still loads it is over."""
        if self.resident_alive:
            return
        if self.running:
            self._unplugged.add(name)
            return
        await self._drop_mods({name})

    async def _drop_mods(self, plugins):
        if self._mods.drop(plugins):
            await self._send(self._mods_snapshot())

    def _loose_notice(self, event):
        """A notice after the turn: a line the transcript keeps travels as a tail item, a log line unstamped."""
        if not event.get("uuid"):
            return {**event, "channel": self.channel}
        self._tail_counts = {key: count + (not notice_hidden(event, json.loads(key))) for key, count in self._tail_counts.items()}
        self._number_tail()
        return self._tail_event([event])

    async def _mod_client(self):
        resident = self._resident
        if resident is None or not resident.connected or not await resident.attach_surface():
            return None
        return resident.client

    async def mod_render(self, component, instance_id, props, columns, rows, offset, placement=mods.DOCK):
        client = await self._mod_client()
        if client is None:
            return None
        pane = next((pane for pane in self._mods.panes if pane.get("id") == instance_id), None)
        site = {
            "title": (pane or {}).get("title") or instance_id,
            "focused": self._mods.focused_id == instance_id,
            "working": self.running,
            "columns": columns,
            "rows": rows,
            "offset": offset,
            "placement": placement,
        }
        sent = tool_props.to_engine(component, props)
        drawn = await (
            mods.render_in_chat(client, component, instance_id, sent)
            if component == mods.THEME
            else mods.render(client, component, instance_id, sent, site)
        )
        return {**drawn, "props": tool_props.to_page(component, props, sent, drawn["props"])}

    async def mod_client_module(self, plugin):
        client = await self._mod_client()
        return await mods.client_module(client, plugin) if client is not None else None

    async def _mod_answer(self, subtype, data):
        """Ask the attached clients what the CLI wants from the surface; the first answer that settles it wins."""
        request = mods.request_event(subtype, data)
        if request is None or not self._sinks:
            return None
        ask = {"future": asyncio.get_running_loop().create_future(), "kind": request["kind"], "pending": len(self._sinks)}
        self._mod_asks[request["id"]] = ask
        try:
            await self._send({**request, "channel": self.channel})
            return await asyncio.wait_for(asyncio.shield(ask["future"]), mods.ANSWER_TIMEOUT)
        except TimeoutError:
            return None
        finally:
            self._mod_asks.pop(request["id"], None)

    def answer_mod(self, rid, answer):
        ask = self._mod_asks.get(rid)
        if ask is None or ask["future"].done():
            return False
        ask["pending"] -= 1
        settled = mods.settled(ask["kind"], answer)
        if settled is not None:
            ask["future"].set_result(settled)
        elif ask["pending"] <= 0:
            ask["future"].set_result(None)
        return True

    async def mod_act(self, action, fields):
        client = await self._mod_client()
        if client is None:
            return None
        async with self._roster_lock if action in mods.ROSTER_ACTIONS else self._mod_lock:
            answer = await mods.act(client, action, fields)
        if answer is None:
            return None
        if action == "site_focus":
            redirect = mods.redirected_focus(fields, answer)
            if redirect is not None:
                await self._emit(redirect)
        elif action in mods.ROSTER_ACTIONS:
            roster = await mods.panes(client)
            if roster is not None:
                await self._emit(roster)
        return answer

    def _track(self, event):
        kind = event.get("type")
        if kind == "dequeued":
            self._settle_dequeued(event)
            self._publish_queue()
            return
        if kind in ("queued", "taken", "requeued"):
            self._publish_queue()
            return
        if kind == "quick_reply":
            for item in self._inflight + self._queued:
                if item.get("id") in event.get("ids", ()):
                    item["quick_reply"] = event.get("text")
            self._publish_queue()
            return
        if kind == "task_running":
            self._background[event.get("id")] = {
                "type": "task_running",
                "id": event.get("id"),
                "task": event.get("task"),
                "agent": bool(event.get("agent")),
                "description": event.get("description"),
            }
            self._publish_activity(self.activity)
            return
        if kind == "task_progress":
            running = self._background.get(event.get("id"))
            if running is not None:
                running.update({key: event.get(key) for key in ("tokens", "tool_uses", "duration_ms")})
            return
        if kind == "agent_result":
            from services import sessions as sessions_service

            if event.get("status") == sessions_service.AGENT_LAUNCHED:
                return
            self._background.pop(event.get("id"), None)
            self._schedule_cooldown()
            self._restart_when_due()
            if self.closing is not None:
                self.closing.retry(persistent_sessions.grace())
            self._publish_activity(self.activity)
            return
        if kind in ("done", "interrupted") and not self.resident_alive:
            self._end_background()
            if self._unplugged:
                unplugged, self._unplugged = self._unplugged, set()
                asyncio.get_running_loop().create_task(self._drop_mods(unplugged))
            return
        if kind in ("session_started", "result"):
            self._publish_activity(self.activity)
            return
        if kind == "compacting":
            self._compacting = True
        elif kind == "compacting_ended":
            self._compacting = False
        elif kind == "compact":
            self._compacting = False
            self.turn_start = None
        elif kind == "status":
            self._health = "retrying" if event.get("kind") == "retrying" else None
        elif kind == "api_error" and event.get("severity") == "error":
            self._health = "failed"
        else:
            return
        self._publish_activity(self.activity)

    async def _send(self, stamped):
        for sink in list(self._sinks):
            await self._send_one(sink, stamped)

    async def _send_one(self, sink, stamped):
        try:
            await sink(stamped)
        except Exception:
            self._sinks.pop(sink, None)

    def _publish_activity(self, activity):
        from services.agent_sessions import watch as agent_watch
        from services.chat_list import hub

        session_id = self.state.session_id
        resident = self.resident_alive
        awaiting = self.awaiting if activity == "waiting" else None
        agent = self.agent
        if self._published_id and self._published_id != session_id:
            hub.set_activity(self._published_id, None, False, kept=False)
            if agent is not None:
                agent_watch.activity(agent.agent_id, agent.cwd, self._published_id, None)
        self._published_id = session_id
        hub.set_activity(session_id, activity, resident, awaiting, bool(self._scheduled), self.request)
        if agent is not None and session_id:
            agent_watch.activity(agent.agent_id, agent.cwd, session_id, activity)
        announced = (activity, resident, awaiting, self.request)
        if announced == self._announced:
            return
        self._announced = announced
        try:
            asyncio.get_running_loop().create_task(self._send_activity(activity, resident, awaiting))
        except RuntimeError:
            pass

    def _activity_event(self, activity, resident, awaiting):
        return {
            "type": "activity",
            "state": activity or "idle",
            "resident": resident,
            "awaiting": awaiting,
            "request": self.request,
            "account": None if self.agent is not None else accounts.resolve(self.state.account),
            "channel": self.channel,
        }

    async def _send_activity(self, activity, resident, awaiting):
        payload = self._activity_event(activity, resident, awaiting)
        for sink in list(self._sinks):
            await self._send_one(sink, payload)

    def generation(self) -> dict:
        if self.agent is not None:
            return {}
        state = self.state
        given = {
            "account": accounts.resolve(state.account),
            "model": state.model,
            "effort": state.effort,
            "ultracode": state.ultracode,
            "permission_mode": state.permission_mode,
        }
        making = {"media": state.media, "media_options": state.media_options} if state.media else {}
        return {**{name: value if name in state.chosen else None for name, value in given.items()}, **making}

    async def announce_generation(self):
        payload = {"type": "generation", **self.generation(), "channel": self.channel}
        for sink in list(self._sinks):
            await self._send_one(sink, payload)
        self._publish_queue()

    def _settle_dequeued(self, event):
        ids = event.get("ids") or []
        for _id in ids:
            self._seen_ids.add(_id)
        consumed = event.get("consumed", 0)
        self._unconsumed -= consumed
        left = [it for it in self._inflight if it.get("id") in ids]
        if left:
            self._inflight = [it for it in self._inflight if it not in left]
            if event.get("uuid"):
                self._drained.set()
        if consumed and self._result_seen:
            self._close_when_settled()

    def _close_when_settled(self):
        """Once the CLI holds none of this turn's messages, the queue stops feeding it."""
        if self._unconsumed > 0:
            return
        self._settled.set()
        if not self._queued:
            self._inbox.put_nowait(_CLOSE)

    def _publish_queue(self):
        """The queue lives here, not in each socket: every attached client renders this
        snapshot instead of its own copy, so two devices on one chat can't drift."""
        try:
            asyncio.get_running_loop().create_task(self._send_queue())
        except RuntimeError:
            pass

    async def _send_queue(self):
        payload = {"type": "queue", "items": self.queued_items(), "quick_reply": self.quick_replies, "channel": self.channel}
        for sink in list(self._sinks):
            await self._send_one(sink, payload)

    def _settle(self):
        self._compacting = False
        self._reassert_meta()

    def _reassert_meta(self):
        from services import sessions as sessions_service

        if self.state.session_id and self.state.cwd and self.agent is None:
            sessions_service.reassert_meta(
                sessions_service.project_key_for(self.state.cwd), self.state.session_id
            )

    @property
    def yolo(self) -> bool:
        return self.agent is None and resolve_permission_mode(self.state.permission_mode, self.state.account) == YOLO_MODE

    async def _ask(self, payload, rid=None):
        """Bridge the SDK's permission/question callback to the client and wait
        for the answer. The wait lives on the session, so it survives reconnects."""
        rid = rid or uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        awaiting = _awaiting_of(payload)
        if awaiting == PERMISSION_KIND:
            payload = {key: value for key, value in payload.items() if key != "summary_whole"} | {"options": with_quick(payload)}
        self._pending[rid] = {"future": future, "event": None, "awaiting": awaiting, "payload": payload}
        self._publish_activity("waiting")
        try:
            self._pending[rid]["event"] = await self._emit(
                {"type": "interaction_request", "id": rid, "awaiting": awaiting, **payload}
            )
            return await future
        finally:
            self._pending.pop(rid, None)
            self._publish_activity(self.activity)
            if not self._pending:
                notifications.read(self.state.session_id)

    def resolve(self, rid, response):
        entry = self._pending.get(rid)
        if entry is None or entry["future"].done():
            return False
        entry["future"].set_result(response)
        return True

    async def announce_resolved(self, rid, option_id, values=None, dismissed=False):
        await self._emit({
            "type": "interaction_resolved",
            "id": rid,
            "option_id": option_id,
            "values": values,
            "dismissed": dismissed,
        })

    def _peer_hold(self, event):
        hold = event["hold"]
        if event["state"] != control_requests.PEER_HELD:
            settled = PEER_DELIVER if event["state"] == control_requests.PEER_RELEASED else PEER_DROP if event.get("outcome") == control_requests.PEER_DENIED else PEER_GONE
            asyncio.get_running_loop().create_task(self._settle_hold(hold, settled))
        elif hold not in self._held:
            rid = self._held[hold] = uuid.uuid4().hex
            asyncio.get_running_loop().create_task(self._ask_peer(hold, rid, event))

    async def _ask_peer(self, hold, rid, event):
        """Ask the person whether a message another session sent, which Claude Code holds, may reach Claude."""
        from services import chat_peers

        if self._held.get(hold) != rid:
            return
        own = self.state.session_id
        sender = chat_peers.sender_of(own, event.get("text")) if event["can_deliver"] else None
        if sender and await asyncio.to_thread(peer_links.allowed, sender, own):
            self._held.pop(hold, None)
            await self._tell_cli(control_requests.PEER_DECISION, hold_id=hold, decision=PEER_DELIVER)
            return
        choices = [
            *([PEER_DELIVER] if event["can_deliver"] else []),
            *([ALWAYS_OPTION] if sender else []),
            PEER_DROP,
        ]
        answer = await self._ask(
            {
                "kind": PEER_KIND,
                "title": event.get("sender"),
                "input": event.get("text") or "",
                **summarized(": ".join(filter(None, (event.get("sender"), event.get("text"))))),
                "variant": event.get("cause"),
                "options": [{"id": choice} for choice in choices],
            },
            rid,
        )
        chosen = answer.get("option_id")
        if self._held.pop(hold, None) is None or chosen not in choices:
            return
        if chosen == ALWAYS_OPTION:
            await asyncio.to_thread(peer_links.allow, sender, own)
        await self._tell_cli(control_requests.PEER_DECISION, hold_id=hold, decision=PEER_DROP if chosen == PEER_DROP else PEER_DELIVER)

    async def _settle_hold(self, hold, outcome):
        rid = self._held.pop(hold, None)
        if rid is not None and self.resolve(rid, {}):
            await self.announce_resolved(rid, outcome, dismissed=True)

    async def _tell_cli(self, subtype, **payload):
        if self.resident_alive:
            return await self._resident.request(subtype, **payload)
        return await self._ask_cli(subtype, **payload)

    async def enqueue(self, mid, text, attachments=None, again=False):
        if mid and not again and (mid in self._seen_ids or any(it["id"] == mid for it in self._queued + self._inflight)):
            return False
        item = {"id": mid, "text": text, "attachments": list(attachments or []), "ts": int(time.time() * 1000)}
        self._queued.append(item)
        await self._inbox.put(item)
        await self._emit({"type": "queued", "id": mid, "text": cross_messages.shown(text), "ts": item["ts"]})
        return True

    async def drain(self):
        while True:
            item = await self._inbox.get()
            if item is _CLOSE:
                return
            if item.get("id") and item["id"] in self._cancelled:
                self._cancelled.discard(item["id"])
                continue
            if shell_commands.pending_command(item["text"]) is not None:
                self._hold(item)
                await self._settled.wait()
                return
            try:
                self._queued.remove(item)
            except ValueError:
                pass
            self._unconsumed += 1
            self._inflight.append(item)
            self._settled.clear()
            yield item

    def _hold(self, item):
        """Put a `!` command back at the head of the queue, where the next turn takes it."""
        behind = []
        while not self._inbox.empty():
            behind.append(self._inbox.get_nowait())
        for pending in (item, *behind):
            self._inbox.put_nowait(pending)

    async def run_shell(self, command):
        """Run a `!` command where the chat's last one ended, streaming its output, and return its prompt."""
        stop = asyncio.Event()
        self._shell_stop = stop

        async def emit(stream, text):
            await self._emit({"type": "shell_output", "stream": stream, "text": text})

        try:
            prompt, _, self._shell_folder = await shell_commands.run(
                self.state.cwd, self._shell_folder, command, emit, stop
            )
        except OSError as exc:
            prompt = shell_commands.prompt_of(command, "", str(exc), shell_commands.FAILED_CODE)
        finally:
            self._shell_stop = None
        await self._emit({"type": "shell_exit", "prompt": prompt})
        return prompt

    async def give_up_turn(self):
        """Stop the running turn and drop what waits in its queue, for a terminal taking the chat over."""
        for item in list(self._queued):
            await self.cancel_queued(item["id"])
        worker = self._worker
        if worker is None or worker.done():
            return
        if self._shell_stop is None:
            await self.interrupt()
            await asyncio.wait({worker}, timeout=STOP_GRACE)
        if worker.done():
            return
        if self._shell_stop is not None:
            self._shell_stop.set()
        try:
            await self._cancel_worker(worker, False)
        finally:
            self._publish_activity(self.activity)

    async def cancel_queued(self, mid):
        item = next((it for it in self._queued if it["id"] == mid), None)
        if item is None:
            return await self._withdraw(mid)
        self._queued.remove(item)
        self._cancelled.add(mid)
        self._seen_ids.add(mid)
        await self._emit({"type": "dequeued", "ids": [mid], "text": "", "consumed": 0, "dropped": True})
        if self._result_seen and not self._queued and self._unconsumed <= 0:
            self._inbox.put_nowait(_CLOSE)
        return True

    async def _ask_cli(self, subtype, **payload):
        transport = self._transport
        worker = self._worker
        if transport is None or worker is None or worker.done():
            return None
        return await transport.ask(subtype, payload)

    async def _take_back(self, item):
        """Ask the CLI to hand back a message it holds in its own queue, while it has not started on it."""
        if not item.get("cli_uuid"):
            return False
        answer = await self._ask_cli("cancel_async_message", message_uuid=item["cli_uuid"])
        return bool((answer or {}).get("cancelled"))

    async def send_now(self, mid):
        """Have the CLI answer a queued message now instead of after the running turn."""
        item = next((it for it in self._inflight if it["id"] == mid), None)
        if item is None or item.get("taken") or not item.get("cli_uuid"):
            return False
        self._drained.clear()
        answer = await self._ask_cli("interrupt", send_now=True, message_uuid=item["cli_uuid"])
        if (answer or {}).get("send_now") == SEND_NOW_STOPPED:
            await self._hand_over()
        return answer is not None

    async def _withdraw(self, mid):
        """Take back a message the CLI still holds; its cancelled lifecycle then ends it here too."""
        item = next((it for it in self._inflight if it["id"] == mid), None)
        return item is not None and not item.get("taken") and await self._take_back(item)

    async def take_queued(self):
        """Take the next queued item out of the queue so it can run as a fresh turn."""
        item = next((it for it in self._queued if it.get("id") not in self._seen_ids), None)
        if item is None:
            return None
        self._queued.remove(item)
        await self._emit({"type": "dequeued", "ids": [item["id"]], "text": cross_messages.typed(item["text"]), "consumed": 0, "ts": item["ts"]})
        carried = []
        while not self._inbox.empty():
            try:
                pending = self._inbox.get_nowait()
            except asyncio.QueueEmpty:
                break
            if pending is not _CLOSE and pending is not item:
                carried.append(pending)
        for pending in carried:
            self._inbox.put_nowait(pending)
        self._stopping = False
        self._drained.set()
        self._publish_queue()
        return item

    def already_consumed(self, mid):
        return bool(mid) and mid in self._seen_ids

    def peek_queued(self):
        return self._queued[0] if self._queued else None

    def queued_items(self):
        return [
            {**item, "text": cross_messages.shown(item["text"]), "attachments": [] if cross_messages.read(item["text"]) else item["attachments"]}
            for item in self._inflight + self._queued if not item.get("taken")
        ]

    async def consumed(self, mid):
        if mid:
            self._seen_ids.add(mid)
        await self._emit({"type": "dequeued", "ids": [mid], "text": "", "consumed": 0})

    async def commit_user(self, mid, text):
        """Record the prompt a turn opens with, and show it to every device before the turn's first event."""
        self._prompt_id, self._prompt_text = mid, cross_messages.shown(text or "")
        if not mid:
            return
        announced = mid in self._seen_ids
        self._seen_ids.add(mid)
        if (text or "").strip().startswith("/"):
            await self._emit({"type": "dequeued", "ids": [mid], "text": "", "consumed": 0})
        elif not announced and self.agent is None:
            await self._emit({"type": "dequeued", "ids": [mid], "text": cross_messages.typed(text or ""), "consumed": 0})

    def start(self, runner_factory, seed_id=None, compacting=False):
        if self.running:
            return False
        self.used_at = time.monotonic()
        carried = []
        while not self._inbox.empty():
            try:
                item = self._inbox.get_nowait()
            except asyncio.QueueEmpty:
                break
            if item is _CLOSE:
                continue
            if seed_id and item.get("id") == seed_id:
                continue
            carried.append(item)
        self._queued = list(carried)
        self._inflight = []
        self._unconsumed = 0
        self._cancelled.clear()
        self._result_seen = False
        self._compacting = compacting
        self._ending = False
        self._health = None
        self._transport = None
        self._prompt_id = None
        self._stopping = False
        self._drained.clear()
        self._settled.clear()
        self._turn_open = True
        self.turn_split = False
        self._worker = asyncio.create_task(self._run(runner_factory))
        self._publish_activity(self.activity)
        for item in carried:
            self._inbox.put_nowait(item)
        self._publish_queue()
        return True

    def set_transport(self, transport):
        self._transport = transport

    async def _send_control(self, subtype: str, **payload) -> bool:
        transport = self._transport
        worker = self._worker
        if transport is None or worker is None or worker.done():
            return False
        try:
            return await transport.control(subtype, payload)
        except Exception as exc:
            logger.warning(f"{subtype} request rejected: {type(exc).__name__}: {exc}")
            return False

    async def _send_stop(self):
        return await self._send_control("interrupt")

    def _retuned(self, key: str, value) -> None:
        if self._resident is not None and self._resident.mark:
            self._resident.mark = {**self._resident.mark, key: value}

    async def set_model(self, model: str | None) -> bool:
        """Retarget the model of the turn already running."""
        changed = await self._send_control("set_model", model=model)
        if changed:
            self._retuned("model", model)
        return changed

    async def set_effort(self, level: str | None, ultracode: bool) -> bool:
        changed = await self._send_control("apply_flag_settings", settings=cli_info.effort_flags(level, ultracode))
        if changed:
            self._retuned("effort", level)
            self._retuned("ultracode", ultracode)
        return changed

    async def set_permission_mode(self, mode: str) -> bool:
        sent = cli_permission_mode(mode)
        changed = await self._send_control("set_permission_mode", mode=sent)
        if changed:
            self._retuned("permission_mode", sent)
        return changed

    async def stop_task(self, tool_use_id: str) -> bool:
        owned = self._owned.get(tool_use_id)
        if owned is not None:
            owned.cancel()
            return True
        running = self._background.get(tool_use_id)
        task_id = running.get("task") if running else None
        if not task_id:
            return False
        if await self._send_control("stop_task", task_id=task_id):
            return True
        client = self._resident.client if self.resident_alive else None
        return client is not None and await mods.request(client, "stop_task", task_id=task_id) is not None

    async def unschedule(self, prompt_id: str) -> bool:
        """Cancel a prompt its CLI keeps scheduled; whether it is gone."""
        if not self.resident_alive or not await mods.unschedule(self._resident.client, prompt_id):
            return False
        left = [item for item in self._scheduled if item["id"] != prompt_id]
        self._schedule(scheduled_prompts.remember(self.state.session_id, left))
        self._schedule_cooldown()
        self._restart_when_due()
        return True

    async def _ask_cli_to_stop(self):
        worker = self._worker
        if not await self._send_stop():
            return False
        try:
            await asyncio.wait_for(asyncio.shield(worker), timeout=STOP_GRACE)
        except TimeoutError:
            return False
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        return True

    async def interrupt(self):
        """User-requested stop. Asking the CLI to end the turn is what commits the
        half-written answer; killing the worker is the fallback."""
        worker = self._worker
        if worker is None or worker.done():
            return
        if self._shell_stop is not None:
            self._shell_stop.set()
            return
        if self._aside:
            await self._decline_permissions()
            return
        try:
            announced = False
            if self._queued or self._inflight:
                announced = await self._stop_and_continue()
                if announced and (self._drained.is_set() or worker.done()):
                    return
            if not announced:
                self._stopping = True
                if await self._ask_cli_to_stop():
                    return
            await self._cancel_worker(worker, announced)
        finally:
            self._publish_activity(self.activity)

    async def _decline_permissions(self):
        """Answer no to what a background subagent asks, which is all a Stop can end while Claude rests."""
        for rid, entry in list(self._pending.items()):
            if entry["awaiting"] == PERMISSION_KIND and rid not in self._held.values() and self.resolve(rid, {"option_id": DENY_OPTION}):
                await self.announce_resolved(rid, DENY_OPTION)

    async def _cancel_worker(self, worker, announced: bool):
        undelivered = self._transport is None
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        if worker.cancelled():
            await self._reclaim_inflight()
            if undelivered and self._prompt_id:
                await self._emit({"type": "dequeued", "ids": [self._prompt_id], "text": self._prompt_text, "consumed": 0})
            if not announced:
                await self._emit({"type": "interrupted"})

    async def _stop_and_continue(self):
        """Stop the running answer and wait for the queue to take over. False when the CLI
        never got the request; a turn that goes quiet instead falls back to the hard stop."""
        self._drained.clear()
        if not await self._send_stop():
            return False
        await self._hand_over()
        return True

    async def _hand_over(self):
        """The running answer was stopped: show it cut and wait for the queue to take over."""
        self._stopping = True
        await self._emit({"type": "interrupted"})
        waiter = asyncio.create_task(self._drained.wait())
        try:
            await asyncio.wait([waiter, self._worker], timeout=STOP_GRACE, return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiter.cancel()
        self._stopping = not self._drained.is_set()

    async def _reclaim_inflight(self):
        """Queue again what the CLI hands back unread; whatever it already holds is never sent twice."""
        returned = [it for it in self._inflight if it.get("id") not in self._seen_ids and await self._take_back(it)]
        self._inflight = [it for it in self._inflight if it not in returned]
        await self._flush_inflight()
        pending = []
        while not self._inbox.empty():
            try:
                it = self._inbox.get_nowait()
            except asyncio.QueueEmpty:
                break
            if it is not _CLOSE:
                pending.append(it)
        self._queued = returned + pending
        for it in self._queued:
            self._inbox.put_nowait(it)
        self._publish_queue()

    async def _flush_inflight(self):
        stuck = [item["id"] for item in self._inflight if item.get("id")]
        self._inflight = []
        self._unconsumed = 0
        if not stuck:
            return
        self._seen_ids.update(stuck)
        await self._emit({"type": "dequeued", "ids": stuck, "text": "", "consumed": 0})

    async def _emit_failure(self, failure):
        account = accounts.resolve(self.state.account)
        if self.agent is None and accounts.login_ended(account):
            failure = {**failure, "signed_out": accounts.label_of(account)}
            settings_store.announce()
        await self._emit(failure)

    async def _emit_error(self, message, told=False):
        if self.agent is None and not told:
            await self._emit_failure(api_error(message, None))
        await self._emit({"type": "error", "message": message})

    async def _run(self, runner_factory):
        resume = None
        told = False
        try:
            async for event in runner_factory(self._ask, self._emit):
                if self._stopping and event.get("type") in ("error", "status"):
                    continue
                if event.get("type") == "error":
                    await self._emit_error(event["message"], told)
                    continue
                if event.get("type") == "api_error":
                    told = True
                    await self._emit_failure(event)
                    continue
                await self._emit(event)
                if event.get("type") == "result":
                    told = False
                    self._result_seen = True
                    self._close_when_settled()
        except asyncio.CancelledError:
            self._settle()
            raise
        except Exception as exc:
            logger.error(f"live session worker failed: {type(exc).__name__}: {exc}")
            if not self._stopping:
                await self._emit_error(f"{type(exc).__name__}: {exc}", told)
            await self._reclaim_inflight()
            await self._emit({"type": "interrupted" if self._stopping else "done"})
            self._settle()
        else:
            await self._flush_inflight()
            await self._emit({"type": "interrupted" if self._stopping else "done"})
            self._settle()
            resume = self.resumer if self._queued else None
        finally:
            self._ending = True
            self._aside = False
            self._rebase_tail()
            self._publish_activity(self.activity)
            if self._sinks:
                self._watch_transcript()
            self._schedule_cooldown()
            if self.resident_alive and self._resident.unread and self.adopter is not None:
                self._aside = self._resident.aside
                asyncio.create_task(self.adopter())
            elif resume is not None:
                asyncio.create_task(resume())
            elif not self._close_when_free():
                self._restart_when_due()


class SessionRegistry:
    """Process-global store of live sessions, keyed by channel. Idle sessions
    (not running and with no socket attached) are reaped after ``grace`` seconds."""

    def __init__(self, *, grace=300.0, clock=time.monotonic):
        self._sessions = {}
        self._idle_since = {}
        self._grace = grace
        self._clock = clock
        self._relief = asyncio.Lock()

    def create(self, state):
        self._sweep()
        channel = uuid.uuid4().hex
        session = LiveSession(channel, state)
        self._sessions[channel] = session
        return session

    def get(self, channel):
        return self._sessions.get(channel)

    def get_by_session(self, session_id, agent=None):
        """The live chat of a session: Claude's when `agent` is None, else that agent's."""
        if not session_id:
            return None
        for session in self._sessions.values():
            if session.state.session_id == session_id and session.state.agent == agent:
                return session
        return None

    async def quiet(self, session_id):
        session = self.get_by_session(session_id)
        if session is None:
            return True
        if session.working:
            return False
        if session.resident_alive and not session.scheduled_tasks:
            await session.release_resident("chat forked")
        return True

    async def end_session(self, session_id):
        for channel, session in list(self._sessions.items()):
            if session.state.session_id != session_id or session.state.agent is not None:
                continue
            del self._sessions[channel]
            self._idle_since.pop(channel, None)
            await session.interrupt()
            await session.release_resident("chat deleted")

    def residents(self):
        return [session for session in self._sessions.values() if session.resident_alive]

    def live(self):
        return list(self._sessions.values())

    def live_session_ids(self):
        """Ids of the Claude chats alive in this process, transcript on disk or not yet."""
        return {s.state.session_id for s in self._sessions.values() if s.state.session_id and s.state.agent is None}

    def committed_cut(self, session_id):
        session = self.get_by_session(session_id)
        if session is None or not session.has_replay:
            return None
        return session.turn_start, session.turn_split

    def resolve_interaction(self, rid, response):
        for session in self._sessions.values():
            if session.resolve(rid, response):
                return session
        return None

    def _sweep(self):
        now = self._clock()
        for channel, session in list(self._sessions.items()):
            if session.keeps_process or session.attached:
                self._idle_since.pop(channel, None)
                continue
            since = self._idle_since.setdefault(channel, now)
            if now - since >= self._grace:
                asyncio.create_task(session.retire())
                del self._sessions[channel]
                self._idle_since.pop(channel, None)

    def busy_channels(self):
        return {
            channel for channel, session in self._sessions.items()
            if session.keeps_process or session.watched
        }

    async def trim(self, keep):
        """Release the least recently used idle chats holding a process, past the configured limit."""
        busy = self.busy_channels() | {keep}
        holding = [session for session in self._sessions.values() if session.holds_process]
        idle = sorted((session for session in holding if session.channel not in busy), key=lambda session: session.used_at)
        excess = len(holding) - max(persistent_sessions.limit(), len(holding) - len(idle))
        for session in idle[:max(excess, 0)]:
            await session.release_process("over the session limit")

    async def relieve(self, keep=None):
        """Below the memory reserve, release the chats holding a process that do nothing, oldest first; whether memory stays short."""
        from services import sessions as sessions_service

        async with self._relief:
            if not persistent_sessions.memory_short():
                return False
            await mcp_lazy.release_idle(persistent_sessions.memory_short)
            if not persistent_sessions.memory_short():
                return False
            sessions_service.release_caches()
            if not persistent_sessions.memory_short():
                return False
            idle = sorted(
                (
                    session for session in self._sessions.values()
                    if session.holds_process and not session.keeps_process and session.channel != keep
                    and (session.agent is None or not session.watched)
                ),
                key=lambda session: session.used_at,
            )
            for session in idle:
                await session.release_process("memory below the reserve")
                if not persistent_sessions.memory_short():
                    return False
            return True

    def on_account(self, account_id):
        return [session for session in self._sessions.values() if session.agent is None and accounts.resolve(session.state.account) == account_id]

    async def release_all(self, sessions, reason):
        for session in sessions:
            if session.running:
                await session.interrupt()
            await session.release_process(reason)


registry = SessionRegistry()


async def close_processes() -> None:
    await persistent_sessions.pool.close_all("server stopping")
    await agent_connections.pool.close_all()
