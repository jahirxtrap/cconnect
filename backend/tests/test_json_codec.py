import json
import math
import random
from collections import OrderedDict, deque, namedtuple
from datetime import datetime, timezone
from pathlib import PurePosixPath
from uuid import UUID

import pytest
from pydantic import BaseModel

from core import json_codec
from core.responses import api_response

Point = namedtuple("Point", "x y")


class Shown(BaseModel):
    name: str = "a"


class Odd:
    def __str__(self) -> str:
        return "odd"


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ({"a": [1, "é 🎉", None, True]}, '{"a":[1,"é 🎉",null,true]}'),
        ([math.nan, math.inf, -math.inf], "[null,null,null]"),
        ([1e16, 1e-7, 0.1 + 0.2, -0.0, 2**63], "[1e+16,1e-7,0.30000000000000004,-0.0,9223372036854775808]"),
        ({1: "a"}, '{"1":"a"}'),
        ([{1}, (1, 2), Point(1, 2), deque([1]), OrderedDict(a=1)], '[[1],[1,2],[1,2],[1],{"a":1}]'),
        ([Shown(), UUID(int=1), PurePosixPath("/a/b"), b"abc"], '[{"name":"a"},"00000000-0000-0000-0000-000000000001","/a/b","abc"]'),
        (datetime(2026, 1, 1, tzinfo=timezone.utc), '"2026-01-01T00:00:00Z"'),
    ],
)
def test_what_the_server_sends_reads_the_same_everywhere(value, written):
    assert json_codec.encode(value).decode() == written


def test_texts_followed_by_numbers_come_out_whole():
    random.seed(7)
    for _ in range(300):
        row = ["x" * random.randint(0, 60) for _ in range(random.randint(0, 80))]
        row += [random.choice([random.randint(-(2**53), 2**53), random.uniform(-1e12, 1e12)]) for _ in range(random.randint(0, 300))]
        assert json.loads(json_codec.encode({"rows": [row, row]})) == {"rows": [row, row]}


@pytest.mark.parametrize("levels", [90, 110, 400])
def test_a_deep_value_is_sent_whole(levels):
    deep: list = [Odd()]
    for _ in range(levels):
        deep = [deep, {"é": 1}]
    written = json.loads(json_codec.encode(deep, fallback=str))
    for _ in range(levels):
        written, beside = written
        assert beside == {"é": 1}
    assert written == ["odd"]


def test_half_an_emoji_does_not_stop_what_goes_with_it():
    assert json.loads(json_codec.encode({"text": "cut \ud83d", "n": 1})) == {"text": "cut \ud83d", "n": 1}


def test_an_unknown_value_takes_the_fallback_it_is_given():
    assert json_codec.encode({"a": Odd()}, fallback=str) == b'{"a":"odd"}'


@pytest.mark.parametrize("raw", [b"", b'{"a": [1, 2', b"[NaN]", b"[1,]", b'"\xff"', b'"\\ud83d"', "nothing"])
def test_what_is_not_json_is_a_value_error(raw):
    with pytest.raises(ValueError):
        json_codec.decode(raw)


def test_bytes_and_text_read_alike():
    assert json_codec.decode(b'{"a":[1,2.5,"\xc3\xa9"]}') == json_codec.decode('{"a":[1,2.5,"é"]}') == {"a": [1, 2.5, "é"]}


def test_a_response_keeps_its_envelope_and_its_type():
    response = api_response({"rate": math.nan})
    assert response.body == b'{"success":true,"status":200,"message":"OK","data":{"rate":null}}'
    assert response.headers["content-type"] == "application/json"
