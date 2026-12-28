"""Plays the audio and video no browser decodes, as segments made while the player asks for them."""

import io
import itertools
import secrets
import threading
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from pathlib import PurePosixPath
from typing import Any

from services.files import StoredFile

PLAYLIST_TYPE = "application/vnd.apple.mpegurl"
SEGMENT_TYPE = "video/mp2t"
SEGMENT_SECONDS = 4

_ROUTE = "/api/media/streams"
_AHEAD = 6
_BEHIND = 3
_REACH = 3
_IDLE_SECONDS = 60
_OPEN_STREAMS = 4
_LONG_SIDE = 1920
_SHORT_SIDE = 1080
_RATE = 25
_TOP_RATE = 60
_SAMPLE_RATE = 48000
_AUDIO_FRAME = 1024
_AUDIO_BITRATE = 192_000
_LEAD_SECONDS = 1
_NEARBY_SECONDS = 10
_TRIED_PACKETS = 300
_SHORTEST_SECONDS = 0.5
_OUTPUT = "segments://index.m3u8"
_X264 = {"preset": "veryfast", "crf": "22", "maxrate": "10M", "bufsize": "20M", "sc_threshold": "0", "forced-idr": "1"}
_TURNS = {90: "transpose=cclock", 180: "hflip,vflip", 270: "transpose=clock"}


class NotPlayable(Exception):
    """A file that holds neither audio nor video, or none this server knows."""


class Damaged(Exception):
    """A file whose audio and video cannot be read, though their formats are known."""


@dataclass(frozen=True)
class _Track:
    index: int
    origin: Fraction


@dataclass(frozen=True)
class _Media:
    duration: float
    video: _Track | None
    audio: _Track | None
    rate: Fraction


def _tracks(container) -> tuple[Any, Any]:
    from av.stream import Disposition

    playable = [stream for stream in container.streams if not stream.disposition & Disposition.attached_pic]
    return tuple(next((stream for stream in playable if stream.type == kind), None) for kind in ("video", "audio"))


def _decoding(container, streams: list) -> list:
    """The tracks that give a frame within their first packets."""
    left = {stream.index: _TRIED_PACKETS for stream in streams}
    found = []
    for packet in container.demux(streams) if streams else ():
        index = packet.stream.index
        if index not in left:
            continue
        left[index] -= 1
        if _decoded(packet):
            found.append(index)
        if index in found or not left[index]:
            del left[index]
        if not left:
            break
    return [stream for stream in streams if stream.index in found]


def _seek(container, seconds: float) -> None:
    """Goes to a moment, or stays where it is in a file that can only be read in order."""
    import av

    with suppress(av.FFmpegError):
        container.seek(round(seconds * av.time_base))


def _length(container, streams: list) -> float:
    """The seconds a file lasts, read to its last packet when it does not say it."""
    import av

    if container.duration:
        return container.duration / av.time_base
    begin = (container.start_time or 0) / av.time_base
    _seek(container, 0)
    ends = [float((packet.pts + (packet.duration or 0)) * packet.time_base) for packet in container.demux(streams) if packet.pts is not None]
    return max(ends, default=begin) - begin


def _described(source: StoredFile) -> _Media:
    import av

    with source.open("rb") as handle, av.open(handle) as container:
        held = [stream for stream in _tracks(container) if stream]
        found = _decoding(container, held)
        if not found:
            raise (Damaged if any(stream.codec_context for stream in held) else NotPlayable)(source.name)
        video, audio = (next((stream for stream in found if stream.type == kind), None) for kind in ("video", "audio"))
        origin = Fraction(container.start_time or 0, av.time_base)
        rate = Fraction(video.average_rate or video.guessed_rate or _RATE) if video else Fraction(_RATE)
        return _Media(
            duration=_length(container, found),
            video=_Track(video.index, origin) if video else None,
            audio=_Track(audio.index, origin) if audio else None,
            rate=rate if 1 <= rate <= _TOP_RATE else Fraction(_RATE),
        )


def _even(value: float) -> int:
    return max(2, round(value / 2) * 2)


def _shown_size(frame, stream) -> tuple[int, int]:
    """The size a frame is shown at, with square pixels and held to Full HD."""
    width, height = frame.width * float(stream.sample_aspect_ratio or 1), float(frame.height)
    scale = min(1, _LONG_SIDE / max(width, height), _SHORT_SIDE / min(width, height))
    return _even(width * scale), _even(height * scale)


class _Pictures:
    """Turns decoded pictures into frames of one size at a steady rate."""

    def __init__(self, stream, track: _Track, rate: Fraction, start: float):
        self.stream, self.track, self.rate, self.start = stream, track, rate, start
        self.size: tuple[int, int] | None = None
        self.shape: Any = None
        self.graph: Any = None

    def _built(self, frame) -> None:
        import av.filter

        turn = round((frame.rotation or 0) % 360)
        shape = (frame.width, frame.height, frame.format.name, turn)
        if shape == self.shape:
            return
        self.shape = shape
        width, height = _shown_size(frame, self.stream)
        if self.size is None:
            self.size = (height, width) if turn in (90, 270) else (width, height)
        graph = av.filter.Graph()
        steps = [
            f"yadif=deint=interlaced,scale={width}:{height},setsar=1",
            *([_TURNS[turn]] if turn in _TURNS else []),
            "scale={}:{}".format(*self.size),
            f"fps={self.rate}:start_time={self.start},tpad=stop=-1:stop_mode=clone,format=yuv420p",
        ]
        last = graph.add_buffer(
            width=frame.width, height=frame.height, format=frame.format, time_base=self.stream.time_base, name="in"
        )
        for step in ",".join(steps).split(","):
            name, _, args = step.partition("=")
            node = graph.add(name, args)
            last.link_to(node)
            last = node
        last.link_to(graph.add("buffersink"))
        graph.configure()
        self.graph = graph

    def frames(self, frame) -> Iterator[Any]:
        if frame is not None:
            if frame.pts is None:
                return
            frame.pts -= round(self.track.origin / self.stream.time_base)
            self._built(frame)
        if self.graph is not None:
            self.graph.vpush(frame)
            yield from _drained(self.graph)


class _Sound:
    """Turns decoded sound into even stereo frames with silence where there is none."""

    def __init__(self, stream, track: _Track, start: float):
        self.stream, self.track, self.start = stream, track, start
        self.shape: Any = None
        self.graph: Any = None

    def _built(self, frame) -> None:
        import av.filter

        shape = (frame.format.name, frame.layout.name, frame.sample_rate)
        if shape == self.shape:
            return
        self.shape = shape
        graph = av.filter.Graph()
        nodes = [
            graph.add_abuffer(
                format=frame.format, layout=frame.layout, sample_rate=frame.sample_rate, time_base=self.stream.time_base
            ),
            graph.add("aresample", f"{_SAMPLE_RATE}:async=1:first_pts={round(self.start * frame.sample_rate)}"),
            graph.add("aformat", f"sample_fmts=fltp:sample_rates={_SAMPLE_RATE}:channel_layouts=stereo"),
            graph.add("apad"),
            graph.add("asetnsamples", str(_AUDIO_FRAME)),
            graph.add("abuffersink"),
        ]
        for node, after in itertools.pairwise(nodes):
            node.link_to(after)
        graph.configure()
        self.graph = graph

    def frames(self, frame) -> Iterator[Any]:
        if frame is not None:
            if frame.pts is None:
                return
            frame.pts -= round(self.track.origin / self.stream.time_base)
            frame.time_base = self.stream.time_base
            self._built(frame)
        if self.graph is not None:
            self.graph.push(frame)
            yield from _drained(self.graph)


def _drained(graph) -> Iterator[Any]:
    import av

    while True:
        try:
            yield graph.pull()
        except (BlockingIOError, av.EOFError):
            return


class _Segment(io.BytesIO):
    """The file the muxer writes one segment into, handed over when it closes it."""

    def __init__(self, done):
        super().__init__()
        self.done = done

    def close(self) -> None:
        if not self.closed:
            self.done(self.getvalue())
        super().close()


class MediaStream:
    """One file being played, converted from where the player is and only a little ahead of it."""

    def __init__(self, source: StoredFile):
        self.source = source
        self.media = _described(source)
        self.count = max(1, ceil((self.media.duration - _SHORTEST_SECONDS) / SEGMENT_SECONDS))
        self.segments: dict[int, bytes] = {}
        self.changed = threading.Condition()
        self.wanted = 0
        self.run = 0
        self.next = -1
        self.closed = False

    def playlist(self, base: str) -> str:
        lengths = [float(SEGMENT_SECONDS)] * (self.count - 1)
        lengths.append(self.media.duration - sum(lengths))
        head = ["#EXTM3U", "#EXT-X-VERSION:3", f"#EXT-X-TARGETDURATION:{ceil(max(lengths))}", "#EXT-X-PLAYLIST-TYPE:VOD"]
        rows = [f"#EXTINF:{length:.3f},\n{base}/{number}.ts" for number, length in enumerate(lengths)]
        return "\n".join([*head, *rows, "#EXT-X-ENDLIST", ""])

    def segment(self, number: int) -> bytes | None:
        """The segment with that number, once it is made; None when the player asks for another place."""
        if not 0 <= number < self.count:
            return None
        with self.changed:
            self.wanted = number
            if number not in self.segments and not 0 <= self.next <= number <= self.next + _REACH:
                self._start(number)
            self.changed.notify_all()
            self.changed.wait_for(lambda: number in self.segments or self.closed or not self._coming(number))
            return self.segments.get(number)

    def close(self) -> None:
        with self.changed:
            self.closed = True
            self.run += 1
            self.segments.clear()
            self.changed.notify_all()

    def _coming(self, number: int) -> bool:
        return 0 <= self.next <= number and number <= max(self.wanted, self.next) + _REACH

    def _start(self, number: int) -> None:
        self.run += 1
        self.next = number
        threading.Thread(target=self._convert, args=(self.run, number), name="media-stream", daemon=True).start()

    def _kept(self, run: int, number: int, body: bytes) -> None:
        with self.changed:
            if run != self.run:
                return
            self.segments[number] = body
            self.next = number + 1
            for old in [held for held in self.segments if not self.wanted - _BEHIND <= held <= self.wanted + _AHEAD + _REACH]:
                del self.segments[old]
            self.changed.notify_all()

    def _may_go_on(self, run: int) -> bool:
        """Whether this conversion is still the one in use, once it is not too far ahead of the player."""
        with self.changed:
            self.changed.wait_for(lambda: run != self.run or self.next <= self.wanted + _AHEAD, timeout=_IDLE_SECONDS)
            return run == self.run and self.next <= self.wanted + _AHEAD

    def _convert(self, run: int, number: int) -> None:
        try:
            self._encode(run, number)
        except Exception:
            pass
        finally:
            with self.changed:
                if run == self.run:
                    self.next = -1
                self.changed.notify_all()

    def _opened(self, run: int):
        def opened(url: str, _flags: int, _options: dict) -> io.BytesIO:
            stem = PurePosixPath(url.rpartition("/")[2]).stem
            return _Segment(lambda body: self._kept(run, int(stem), body)) if stem.isdecimal() else io.BytesIO()

        return opened

    def _encode(self, run: int, number: int) -> None:
        import av

        start = number * SEGMENT_SECONDS
        media = self.media
        with self.source.open("rb") as handle, av.open(handle) as container:
            tracks = [track for track in (media.video, media.audio) if track]
            streams = [container.streams[track.index] for track in tracks]
            for stream in streams:
                if stream.type == "video":
                    stream.thread_type = "AUTO"
            if start:
                _seek(container, start + float(tracks[0].origin))
            output = _Output(self._opened(run), media, number, self.count)
            makers = {
                track.index: _Pictures(stream, track, media.rate, start) if stream.type == "video" else _Sound(stream, track, start)
                for track, stream in zip(tracks, streams)
            }
            for packet in container.demux(streams):
                maker = makers[packet.stream.index]
                for frame in _decoded(packet):
                    if frame.time is not None and frame.time - float(maker.track.origin) < start - _LEAD_SECONDS:
                        continue
                    for made in maker.frames(frame):
                        if output.write(made) and not self._may_go_on(run):
                            return
                if output.complete:
                    break
            for maker in makers.values():
                last = _last_before(container, maker, start) if maker.graph is None else None
                if last:
                    last.pts = round((start + maker.track.origin) / maker.stream.time_base)
                    list(maker.frames(last))
                for made in maker.frames(None):
                    if output.write(made) and not self._may_go_on(run):
                        return
                    if output.full(made):
                        break
            output.close()


def _decoded(packet) -> list:
    """The frames in a packet, none when it is damaged."""
    import av

    try:
        return packet.decode()
    except av.FFmpegError:
        return []


def _last_before(container, maker: _Pictures | _Sound, start: float) -> Any:
    """The last frame of a track that ends before `start`, looked for nearby and then from the beginning."""
    origin = float(maker.track.origin)
    for back in (_NEARBY_SECONDS, start):
        _seek(container, max(0, start - back) + origin)
        last = None
        for packet in container.demux(maker.stream):
            last = next((frame for frame in reversed(_decoded(packet))), last)
        if last:
            return last
    return None


class _Output:
    """The encoders and the muxer that cuts a segment at every key frame."""

    def __init__(self, io_open, media: _Media, number: int, count: int):
        import av

        self.count = count
        self.end = media.duration
        self.rate = media.rate
        self.cut = number
        self.video: Any = None
        self.audio: Any = None
        self.media = media
        self.done: set[str] = set()
        self.container = av.open(
            _OUTPUT,
            "w",
            format="hls",
            io_open=io_open,
            container_options={
                "hls_time": "0.1" if media.video else str(SEGMENT_SECONDS),
                "hls_segment_filename": "segments://%d.ts",
                "hls_flags": "independent_segments",
                "start_number": str(number),
                "max_interleave_delta": "0",
            },
        )
        self.waiting: list = []
        if media.audio:
            self.audio = self.container.add_stream("aac", rate=_SAMPLE_RATE, layout="stereo")
            self.audio.codec_context.bit_rate = _AUDIO_BITRATE

    @property
    def complete(self) -> bool:
        return len(self.done) == sum(1 for track in (self.media.video, self.media.audio) if track)

    def full(self, frame) -> bool:
        return self._kind(frame) in self.done

    @staticmethod
    def _kind(frame) -> str:
        return "audio" if hasattr(frame, "samples") else "video"

    def write(self, frame) -> bool:
        """Encodes a frame; whether a new segment starts with it."""
        kind = self._kind(frame)
        if kind in self.done:
            return False
        if frame.time >= self.end:
            self.done.add(kind)
            return False
        if kind == "video" and self.video is None:
            self._add_video(frame)
        self.waiting.append(frame)
        if self.media.video and self.video is None:
            return False
        held, self.waiting = self.waiting, []
        return any([self._encoded(one) for one in held])

    def _add_video(self, frame) -> None:
        self.video = self.container.add_stream("libx264", rate=self.rate, options=_X264)
        self.video.width, self.video.height, self.video.pix_fmt = frame.width, frame.height, "yuv420p"
        context = self.video.codec_context
        context.max_b_frames = 0
        context.gop_size = ceil(self.rate * SEGMENT_SECONDS * 2)

    def _encoded(self, frame) -> bool:
        from av.video.frame import PictureType

        kind = self._kind(frame)
        starts = self.cut < self.count and frame.time >= self.cut * SEGMENT_SECONDS
        if kind == "video":
            frame.pict_type = PictureType.I if starts else PictureType.NONE
        cuts = starts and kind == ("video" if self.media.video else "audio")
        if cuts:
            self.cut += 1
        stream = self.video if kind == "video" else self.audio
        self.container.mux(stream.encode(frame))
        return cuts

    def close(self) -> None:
        for frame in self.waiting:
            self._encoded(frame)
        for stream in (self.video, self.audio):
            if stream:
                self.container.mux(stream.encode(None))
        self.container.close()


class _Streams:
    """The files being played, the least recently used closed when there are too many."""

    def __init__(self):
        self.open: OrderedDict[str, MediaStream] = OrderedDict()
        self.lock = threading.Lock()

    def start(self, source: StoredFile) -> tuple[str, MediaStream]:
        stream = MediaStream(source)
        key = secrets.token_urlsafe(16)
        with self.lock:
            self.open[key] = stream
            dropped = [self.open.popitem(last=False)[1] for _ in range(len(self.open) - _OPEN_STREAMS)]
        for old in dropped:
            old.close()
        return key, stream

    def get(self, key: str) -> MediaStream | None:
        with self.lock:
            if key in self.open:
                self.open.move_to_end(key)
            return self.open.get(key)

    def playlist(self, source: StoredFile) -> str:
        """The segments a file is played in."""
        import av

        try:
            key, stream = self.start(source)
        except av.FFmpegError as exc:
            raise Damaged(source.name) from exc
        return stream.playlist(f"{_ROUTE}/{key}")

    def stop(self, key: str) -> None:
        with self.lock:
            stream = self.open.pop(key, None)
        if stream:
            stream.close()


streams = _Streams()
