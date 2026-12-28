import io
from fractions import Fraction

import av
import pytest
from PIL import Image

from services import attachments, file_info
from services.media_stream import SEGMENT_SECONDS, Damaged, MediaStream, NotPlayable, streams

RATE = 10
SAMPLE_RATE = 44100
SIZE = (128, 96)


def _clip(path, seconds: float, video: str | None = "mpeg4", audio: str | None = "mp2", offset: int = 0, picture_seconds: float = 0):
    with av.open(str(path), "w") as box:
        picture = box.add_stream(video, rate=RATE) if video else None
        sound = box.add_stream(audio, rate=SAMPLE_RATE, layout="stereo") if audio else None
        if picture:
            shape = picture.codec_context
            shape.width, shape.height, shape.pix_fmt = *SIZE, "yuv420p"
            for index in range(round((picture_seconds or seconds) * RATE)):
                frame = av.VideoFrame(*SIZE, "yuv420p")
                for plane in frame.planes:
                    plane.update(bytes([(index * 5) % 255]) * plane.buffer_size)
                frame.pts, frame.time_base = index + offset * RATE, Fraction(1, RATE)
                box.mux(picture.encode(frame))
        if sound:
            size = sound.codec_context.frame_size or 1152
            for start in range(0, round(seconds * SAMPLE_RATE), size):
                frame = av.AudioFrame(sound.codec_context.format.name, "stereo", size)
                for plane in frame.planes:
                    plane.update(bytes(plane.buffer_size))
                frame.sample_rate, frame.time_base = SAMPLE_RATE, Fraction(1, SAMPLE_RATE)
                frame.pts = start + offset * SAMPLE_RATE
                box.mux(sound.encode(frame))
        for stream in filter(None, (picture, sound)):
            box.mux(stream.encode(None))
    return path


def _spans(body: bytes) -> dict[str, tuple[float, float]]:
    times: dict[str, list[float]] = {}
    with av.open(io.BytesIO(body)) as box:
        for packet in box.demux():
            if packet.pts is not None:
                times.setdefault(packet.stream.type, []).append(float(packet.pts * packet.time_base))
    return {kind: (min(found), max(found)) for kind, found in times.items()}


@pytest.fixture
def playing():
    opened = []

    def play(path) -> MediaStream:
        opened.append(MediaStream(path))
        return opened[-1]

    yield play
    for stream in opened:
        stream.close()


@pytest.mark.parametrize("offset", [0, 600])
def test_a_video_is_played_from_the_start_and_from_any_place(tmp_path, playing, offset):
    stream = playing(_clip(tmp_path / "clip.ts", 34, "mpeg2video", offset=offset))
    assert stream.count == 9
    for number in (0, 1, 7, 2, 8):
        spans = _spans(stream.segment(number))
        for first, last in spans.values():
            assert abs(first - number * SEGMENT_SECONDS) < 0.15
            assert last < (number + 1) * SEGMENT_SECONDS + 0.1
        assert set(spans) == {"video", "audio"}
    assert stream.segment(9) is None


def test_sound_alone_and_a_silent_video_are_played(tmp_path, playing):
    sound = playing(_clip(tmp_path / "song.aiff", 10, None, "pcm_s16be"))
    assert [set(_spans(sound.segment(number))) for number in (0, 2)] == [{"audio"}, {"audio"}]
    silent = playing(_clip(tmp_path / "clip.avi", 6, audio=None))
    assert abs(_spans(silent.segment(1))["video"][0] - SEGMENT_SECONDS) < 0.15


def test_sound_longer_than_the_picture_keeps_every_segment(tmp_path, playing):
    path = _clip(tmp_path / "clip.avi", 14, picture_seconds=3)
    stream = playing(path)
    assert all(set(_spans(stream.segment(number))) == {"video", "audio"} for number in range(stream.count))
    assert set(_spans(playing(path).segment(stream.count - 1))) == {"video", "audio"}


def test_a_video_turned_by_its_camera_is_played_upright(tmp_path, playing):
    path = tmp_path / "phone.mov"
    width, height = SIZE
    with av.open(str(path), "w") as box:
        picture = box.add_stream("mpeg4", rate=RATE)
        shape = picture.codec_context
        shape.width, shape.height, shape.pix_fmt = width, height, "yuv420p"
        picture.set_display_rotation(90)
        lit_on_the_left = Image.new("RGB", SIZE)
        lit_on_the_left.paste("white", (0, 0, width // 2, height))
        for index in range(RATE * 2):
            frame = av.VideoFrame.from_image(lit_on_the_left).reformat(format="yuv420p")
            frame.pts, frame.time_base = index, Fraction(1, RATE)
            box.mux(picture.encode(frame))
        box.mux(picture.encode(None))
    with av.open(io.BytesIO(playing(path).segment(0))) as box:
        shown = next(box.decode(video=0)).to_image().convert("L")
    assert shown.size == (height, width)
    assert shown.getpixel((height // 2, width - 8)) > 200 and shown.getpixel((height // 2, 8)) < 50


def test_a_stream_is_listed_whole_and_stops_when_told(tmp_path):
    path = _clip(tmp_path / "clip.avi", 9)
    playlist = streams.playlist(path)
    segments = [line for line in playlist.splitlines() if line.endswith(".ts")]
    assert len(segments) == 3 and playlist.endswith("#EXT-X-ENDLIST\n")
    key = segments[0].split("/")[-2]
    assert streams.get(key).segment(0)
    streams.stop(key)
    assert streams.get(key) is None


def test_a_damaged_file_is_told_from_one_with_nothing_to_play(tmp_path):
    damaged = tmp_path / "notes.avi"
    damaged.write_text("not a video")
    with pytest.raises(Damaged):
        streams.playlist(damaged)
    subtitles = tmp_path / "words.srt"
    subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
    with pytest.raises(NotPlayable):
        streams.playlist(subtitles)


class _InOrder:
    """A file that can only be read from beginning to end, such as an old Flash video."""

    def __init__(self, container):
        self.container = container

    def __getattr__(self, name):
        return getattr(self.container, name)

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        self.container.close()

    def seek(self, *_args, **_options):
        raise av.error.PermissionError(1, "Operation not permitted")


def test_a_video_that_can_only_be_read_in_order_is_played_and_pictured(tmp_path, playing, monkeypatch):
    path = _clip(tmp_path / "old.flv", 14, "flv", None)
    opened = av.open
    monkeypatch.setattr(av, "open", lambda *args, **options: opened(*args, **options) if "w" in args else _InOrder(opened(*args, **options)))
    stream = playing(path)
    assert abs(_spans(stream.segment(2))["video"][0] - 2 * SEGMENT_SECONDS) < 0.15
    assert attachments.video_still(path, 64) is not None


def test_a_video_tells_whether_every_browser_plays_its_sound(tmp_path):
    assert file_info.describe(_clip(tmp_path / "a.mkv", 1, "mpeg4", "ac3"))["media"]["audio"]["common"] is False
    assert file_info.describe(_clip(tmp_path / "b.mkv", 1, "mpeg4", "aac"))["media"]["audio"]["common"] is True
