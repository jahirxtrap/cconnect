import json

import pytest

from core import db
from services import claude_assets, claude_runtime, prompt_updates, providers

SCOPE = {**providers.TERMINAL_SCOPE, "chat": True}
APP = ["media.blocks", "media.gallery"]
BLOCKS, STEPS, USER = "# Rich blocks", "# Next steps", "# User instructions"


@pytest.fixture(autouse=True, scope="module")
def database():
    db.init_db()


class Transcript:
    def __init__(self, path):
        self.path = path
        self.rows = []

    def write(self, **attachment):
        self.rows.append({"type": "attachment", "attachment": attachment})
        self.path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in self.rows), encoding="utf-8")

    def record(self, *prompt):
        self.write(type="prompt_snapshot", systemPrompt=["You are an agent.", *prompt])

    def told(self, guides, part=prompt_updates.SHORT):
        answer = prompt_updates.answer(self.path, guides, part)
        text = (answer.get("hookSpecificOutput") or {}).get("additionalContext", "")
        if text:
            self.write(type="hook_additional_context", content=[text])
        return text


@pytest.fixture
def transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(prompt_updates, "CLAUDE_PROJECTS_DIR", str(tmp_path))
    return Transcript(tmp_path / "chat.jsonl")


def test_a_chat_that_began_without_the_app_hears_of_its_blocks_once(transcript):
    transcript.record(claude_runtime.system_append(None, [], SCOPE))
    guides = claude_runtime.system_guides(None, APP, SCOPE)
    told = transcript.told(guides)
    assert guides[BLOCKS] in told
    assert guides["# The chat"] not in told
    assert transcript.told(guides) == ""


def test_the_latest_words_count_when_a_section_goes_back_to_what_it_was(transcript):
    transcript.record("# Colors\n\nGreen.")
    assert "Blue." in transcript.told({"# Colors": "# Colors\n\nBlue."})
    assert "Green." in transcript.told({"# Colors": "# Colors\n\nGreen."})
    assert transcript.told({"# Colors": "# Colors\n\nGreen."}) == ""


def test_a_section_taken_away_is_said_to_be_gone_only_if_it_was_told(transcript):
    transcript.record("# Colors\n\nGreen.")
    gone = {"# Colors": "", "# Trees": ""}
    told = transcript.told(gone)
    assert f"# Colors\n\n{prompt_updates.GONE}" in told
    assert "# Trees" not in told
    assert transcript.told(gone) == ""


def test_a_compacted_chat_starts_over_from_what_the_cli_records_next(transcript):
    transcript.record("# Colors\n\nGreen.")
    transcript.told({"# Colors": "# Colors\n\nBlue."})
    transcript.rows.append({"type": "system", "subtype": "compact_boundary"})
    transcript.record("# Colors\n\nGreen.")
    assert "Blue." in transcript.told({"# Colors": "# Colors\n\nBlue."})


def test_a_chat_with_nothing_recorded_is_told_nothing(transcript, tmp_path):
    transcript.write(type="other")
    assert transcript.told({"# Colors": "# Colors\n\nBlue."}) == ""
    assert prompt_updates.answer(tmp_path / "missing.jsonl", {"# Colors": "Blue."}, prompt_updates.SHORT) == {}


@pytest.mark.parametrize("place", [r"\\elsewhere\share\chat.jsonl", "{folder}/../chat.jsonl", "{folder}/chat.txt", "chat.jsonl", None])
def test_only_a_transcript_of_claude_is_ever_opened(transcript, tmp_path, monkeypatch, place):
    monkeypatch.setattr(prompt_updates.sessions, "instructions_told", lambda *_: pytest.fail("opened"))
    path = place and place.format(folder=tmp_path)
    assert prompt_updates.answer(path, {"# Colors": "Blue."}, prompt_updates.SHORT) == {}


def test_long_instructions_go_apart_and_are_known_by_what_the_cli_keeps_of_them(transcript):
    transcript.record("# Colors\n\nGreen.")
    guides = {"# Colors": "# Colors\n\nBlue.", USER: f"{USER}\n\n" + "Water the plants. " * 900}
    short, long = (prompt_updates.answer(transcript.path, guides, part) for part in prompt_updates.PARTS)
    said = [answer["hookSpecificOutput"]["additionalContext"] for answer in (short, long)]
    assert "Blue." in said[0] and USER not in said[0] and len(said[0]) <= prompt_updates.HOOK_LIMIT
    assert guides[USER] in said[1] and "Blue." not in said[1]
    transcript.write(type="hook_additional_context", content=[said[0]])
    transcript.write(type="hook_additional_context", content=[f"<persisted-output>\nPreview:\n{said[1][:2000]}"])
    assert [prompt_updates.answer(transcript.path, guides, part) for part in prompt_updates.PARTS] == [{}, {}]


def test_what_the_person_wrote_keeps_its_own_headings_in_one_section(monkeypatch):
    monkeypatch.setattr(claude_assets, "get_user_prompt", lambda: "Be brief.\n\n# Next steps\n\nNone, please.")
    guides = claude_runtime.system_guides(None, APP, SCOPE)
    assert guides[USER].endswith("# Next steps\n\nNone, please.")
    assert guides[STEPS] and "None, please." not in guides[STEPS]
