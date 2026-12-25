import json

import pytest

from services import sessions

FOLDER = "/home/user/.cconnect/data/shared/-home-user/uploads"


@pytest.mark.parametrize("prompt, shown", [
    (f"read this\n@{FOLDER}/Annual report (1).pdf", "read this\nAnnual report (1).pdf"),
    (f'read this\n@"{FOLDER}/Annual report (1).pdf" @{FOLDER}/a.png', "read this\nAnnual report (1).pdf a.png"),
    ('open @"C:\\Users\\a b\\data\\shared\\key\\My sheet.xlsx" and tell', "open My sheet.xlsx and tell"),
    ("fix @src/App.svelte and/or @lib/b.ts", "fix @src/App.svelte and/or @lib/b.ts"),
])
def test_a_chat_is_listed_by_its_first_prompt_without_the_folders_of_its_files(tmp_path, prompt, shown):
    file = tmp_path / "session.jsonl"
    file.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}) + "\n", encoding="utf-8")
    assert sessions._session_meta(file)[1] == shown
