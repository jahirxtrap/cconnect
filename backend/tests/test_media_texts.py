import json
import re

import pytest

from core import db, paths
from mcps import media
from services import claude_runtime, providers

CLIENT = paths.BACKEND_DIR.parent / "client" / "src" / "lib" / "data" / "clientCapabilities.ts"
DECLARED = re.findall(r'"([\w.]+)"', CLIENT.read_text(encoding="utf-8"))
BLOCKS_ONLY = ["media.blocks", "media.gallery"]


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


def _block(capability: str) -> str:
    return next(entry["block"] for entry in media.MEDIA if entry["capability"] == capability)


def test_the_app_declares_everything_the_model_is_told_it_draws():
    assert {entry["capability"] for entry in media.MEDIA} <= set(DECLARED)


def test_the_formats_named_to_the_model_are_ones_the_app_opens():
    known = json.loads((paths.BACKEND_DIR / "core" / "media" / "formats.json").read_text(encoding="utf-8"))
    opened = {ending for kinds in known.values() for endings in kinds.values() for ending in endings}
    named = re.findall(r"\b[A-Z]{3,}\b", _block("media.any_format"))
    assert named and {name.lower() for name in named} <= opened


@pytest.mark.parametrize("capability", ["media.any_format", "media.document", "media.files", "media.markdown_extended"])
def test_a_client_that_does_not_draw_something_is_not_told_about_it(capability):
    assert _block(capability) in media.block_types(DECLARED)
    assert _block(capability) not in media.block_types(BLOCKS_ONLY)


def test_a_terminal_hears_of_the_files_the_app_opens_but_not_of_what_its_text_cannot_draw():
    told = claude_runtime.system_append(None, DECLARED, providers.TERMINAL_SCOPE)
    assert _block("media.any_format") in told
    assert _block("media.markdown_extended") not in told
