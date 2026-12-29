import asyncio
import subprocess
import threading
from pathlib import Path

import pytest
from watchfiles import Change

from services import project_files, project_watch

KEY = "project"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    for name in ("app", "site"):
        repo = tmp_path / name
        (repo / "src" / "deep").mkdir(parents=True)
        (repo / "src" / "deep" / "main.py").write_text("one\n", encoding="utf-8")
        (repo / ".gitignore").write_text("build/\n", encoding="utf-8")
        _git(repo, "init")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-m", "start")
        (repo / "build").mkdir()
    monkeypatch.setattr(project_files, "root_for", lambda key: tmp_path if key == KEY else None)
    project_files.invalidate()
    return tmp_path


def _named(root: Path, folders: tuple[str, ...]) -> set[str]:
    return {Path(folder).relative_to(root).as_posix() for folder in folders}


def test_a_folder_of_repositories_watches_what_each_of_them_tracks(workspace):
    targets, needed = project_watch._targets(workspace, frozenset())
    assert _named(workspace, needed) == {".", "app/.git", "site/.git"}
    assert _named(workspace, targets) == {".", *(f"{repo}/{folder}".removesuffix("/") for repo in ("app", "site") for folder in ("", ".git", "src", "src/deep"))}


def test_a_folder_inside_a_repository_watches_only_its_own(workspace):
    targets, _ = project_watch._targets(workspace / "app" / "src", frozenset())
    assert set(targets) == {str(workspace / "app" / folder) for folder in (".git", "src", "src/deep")}


def test_a_folder_just_made_is_watched_with_what_it_holds_unless_ignored(workspace):
    (workspace / "app" / "src" / "new" / "inner").mkdir(parents=True)
    (workspace / "app" / "build" / "out").mkdir()
    added = {(Change.added, str(workspace / "app" / folder)) for folder in ("src/new", "build")}
    assert project_watch._made(workspace, added) == {"app/src/new", "app/src/new/inner"}


class Client:
    def __init__(self):
        self.hub = project_watch.ProjectWatchHub()

    async def __aenter__(self):
        await self.hub.start()
        self.queue = self.hub.subscribe()
        await asyncio.to_thread(self.hub.watch, self.queue, KEY)
        await asyncio.sleep(0.3)
        return self

    async def __aexit__(self, *_):
        await asyncio.to_thread(self.hub.stop)

    async def hears_of(self, path: str) -> None:
        async def heard():
            while path not in (await self.queue.get())["paths"]:
                pass

        await asyncio.wait_for(heard(), 5)


def _changed(root: Path) -> list[str]:
    return [item["path"] for item in project_files.changes(root)]


async def test_an_edit_in_a_repository_inside_reaches_the_list_of_changes(workspace):
    async with Client() as client:
        assert _changed(workspace) == []
        (workspace / "site" / "src" / "deep" / "main.py").write_text("two\n", encoding="utf-8")
        await client.hears_of("site/src/deep/main.py")
        assert _changed(workspace) == ["site/src/deep/main.py"]


async def test_a_file_written_later_in_a_folder_made_empty_is_told(workspace):
    async with Client() as client:
        (workspace / "app" / "src" / "new").mkdir()
        await client.hears_of("app/src/new")
        assert _changed(workspace) == []
        await asyncio.sleep(0.3)
        (workspace / "app" / "src" / "new" / "a.txt").write_text("x", encoding="utf-8")
        await client.hears_of("app/src/new/a.txt")
        assert _changed(workspace) == ["app/src/new/a.txt"]


def test_a_system_that_cannot_watch_it_all_keeps_the_needed_part(workspace, monkeypatch):
    asked = []

    def limited(*folders, **_):
        asked.append(folders)
        if len(folders) > 3:
            raise OSError("watch limit reached")
        return iter(())

    monkeypatch.setattr(project_watch, "changes_in", limited)
    targets, needed = project_watch._targets(workspace, frozenset())
    project_watch.ProjectWatchHub()._watch(KEY, workspace, targets, needed, threading.Event())
    assert asked == [targets, needed]
