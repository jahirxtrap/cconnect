import io
import json
import zipfile

import pytest

from core import paths
from services import pack_format
from services.pack_format import PackFormatError

MANIFEST = {"schema": pack_format.SCHEMA["schema"], "name": "Night Owl", "version": "1.0.0"}
THEME = {"name": "Night", "kind": "dark", "colors": {"background": "#101010"}}


def _packed(files: dict, root: str = "") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(root + name, content if isinstance(content, (str, bytes)) else json.dumps(content))
    return buffer.getvalue()


def _minimal(**files) -> dict:
    return {pack_format.MANIFEST: MANIFEST, "themes/night.json": THEME, **files}


def _code(data: bytes) -> str:
    with pytest.raises(PackFormatError) as caught:
        pack_format.read_pack(data)
    return caught.value.code


def test_a_minimal_pack_reads():
    info = pack_format.read_pack(_packed(_minimal()))
    assert info["id"] == "night-owl"
    assert info["contents"]["themes"] == 1


def test_a_pack_inside_one_folder_reads():
    assert pack_format.read_pack(_packed(_minimal(), root="night-owl/"))["id"] == "night-owl"


@pytest.mark.parametrize("name", ["../escape.json", "themes/../../escape.json", "/absolute.json"])
def test_paths_that_climb_out_are_refused(name):
    assert _code(_packed({**_minimal(), name: "{}"})) == "format"


def test_not_a_zip():
    assert _code(b"plain text") == "archive"


def test_a_built_in_id_is_reserved():
    manifest = {**MANIFEST, "id": pack_format.BUILTIN_IDS[0]}
    assert _code(_packed({pack_format.MANIFEST: manifest, "themes/night.json": THEME})) == "reserved"


def test_a_newer_format_is_refused():
    manifest = {**MANIFEST, "schema": pack_format.SCHEMA["schema"] + 1}
    assert _code(_packed({pack_format.MANIFEST: manifest, "themes/night.json": THEME})) == "schema"


def test_an_unknown_manifest_field_is_refused():
    assert _code(_packed({pack_format.MANIFEST: {**MANIFEST, "script": "run.sh"}, "themes/night.json": THEME})) == "key"


def test_a_color_must_be_hex():
    theme = {**THEME, "colors": {"background": "red"}}
    assert _code(_packed({pack_format.MANIFEST: MANIFEST, "themes/night.json": theme})) == "color"


def test_themes_cannot_inherit_in_a_circle():
    files = {
        pack_format.MANIFEST: MANIFEST,
        "themes/day.json": {**THEME, "name": "Day", "extends": "night"},
        "themes/night.json": {**THEME, "extends": "day"},
    }
    assert _code(_packed(files)) == "cycle"


def test_a_missing_parent_theme_is_refused():
    assert _code(_packed({pack_format.MANIFEST: MANIFEST, "themes/night.json": {**THEME, "extends": "nowhere"}})) == "reference"


def test_a_pack_with_nothing_in_it():
    assert _code(_packed({pack_format.MANIFEST: MANIFEST})) == "empty"


@pytest.mark.parametrize("pack", pack_format.BUILTIN_IDS)
def test_built_in_packs_follow_the_format(pack, monkeypatch):
    monkeypatch.setattr(pack_format, "BUILTIN_IDS", [])
    folder = paths.BUILTIN_PACKS_DIR / pack
    files = {file.relative_to(folder).as_posix(): file.read_bytes() for file in folder.rglob("*") if file.is_file()}
    assert pack_format.read_pack(_packed(files))["id"] == pack
