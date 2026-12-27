"""The state of devops-cli's own source checkout, which a review compares at start and end (#1142)."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import time_machine

from devops_cli.config.defaults import DEFAULT_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.config.settings import reset_settings_cache
from devops_cli.core import process
from devops_cli.core.repo import (
    _own_source_dir,
    create_store_file,
    get_repo_origin_name,
    install_own_source_dir,
    list_repo_files,
    own_source_state,
    reset_own_source_dir,
    reset_repo_caches,
    resolve_data_path,
)
from devops_cli.core.untrusted_trees import reading_untrusted_trees
from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessFake

pytestmark = pytest.mark.live("git")

if TYPE_CHECKING:
    pass


def test_own_source_state_changes_with_each_edit_and_commit(
    tmp_path: Path, git_fake: GitFake
) -> None:
    """A commit changes it, and so does a further edit to a file that is already modified; a
    new untracked file does not."""
    git_fake.replay("source_state")
    package = tmp_path / "own" / "src" / "devops_cli"
    package.mkdir(parents=True)
    (tmp_path / "own" / ".git").mkdir()
    module = package / "__init__.py"
    module.write_text('"""devops-cli."""\n', encoding="utf-8")

    states = [own_source_state(package)]
    (package / "untracked.py").write_text("x = 1\n", encoding="utf-8")
    states.append(own_source_state(package))
    for text in ("x = 1\n", "x = 2\n"):
        module.write_text(text, encoding="utf-8")
        states.append(own_source_state(package))
    states.append(own_source_state(package))

    assert (states[0] == states[1], len(set(states[1:])), all(states)) == (True, 4, True)


def test_an_installed_copy_has_no_source_state() -> None:
    """devops-cli installed in site-packages, as every test runs it, reads no checkout."""
    assert own_source_state() is None


def test_a_reset_of_the_caches_keeps_the_installed_source_directory(tmp_path: Path) -> None:
    """A test that clears the repository caches in its middle stays where the floor put it; only
    `reset_own_source_dir` removes the directory."""
    install_own_source_dir(tmp_path)

    reset_repo_caches()
    kept = _own_source_dir()
    reset_own_source_dir()

    assert (kept, _own_source_dir() == tmp_path) == (tmp_path, False)


@time_machine.travel(datetime(2026, 11, 11, 3, 32, 13, tzinfo=UTC), tick=False)
def test_two_store_files_of_one_second_are_two_files(isolate_data_dir: Path) -> None:
    """The store folder does not exist yet, and both calls read the same second (#4488)."""
    first = create_store_file("roadmap_eval/verify")
    second = create_store_file("roadmap_eval/verify")

    assert first != second
    assert first.parent == second.parent == isolate_data_dir / "roadmap_eval" / "verify"
    assert all(path.name.startswith("20261111T033213Z-") for path in (first, second))
    assert all(path.suffix == ".json" and path.is_file() for path in (first, second))


def test_resolve_data_path_writes_self_ignoring_gitignore_for_relative_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Relative `data.dir` writes `<data root>/.gitignore` so git ignores untracked cache files
    (#8966)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    monkeypatch.delenv("DEVOPS_CLI_DATA_DIR", raising=False)
    reset_settings_cache()

    cache_dir = resolve_data_path(Path(".data/cache"), start_path=repo)
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "entry.json").write_text("{}", encoding="utf-8")

    gitignore = repo / ".data" / ".gitignore"
    assert gitignore.read_text(encoding="utf-8") == "# Automatically created by devops-cli.\n*\n"
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert status == ""


def test_resolve_data_path_preserves_existing_data_gitignore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An existing `.data/.gitignore` keeps its exact bytes (#8966)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    custom = b"*.tmp\n!keep.json\n"
    existing = repo / ".data" / ".gitignore"
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes(custom)

    monkeypatch.delenv("DEVOPS_CLI_DATA_DIR", raising=False)
    reset_settings_cache()

    resolve_data_path(Path(".data/cache"), start_path=repo)

    assert existing.read_bytes() == custom


def test_resolve_data_path_skips_gitignore_when_data_dir_is_absolute_or_user_root(
    tmp_path: Path, isolate_user_data_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Absolute `DEVOPS_CLI_DATA_DIR` and untrusted review user data roots create no `.gitignore`
    (#8966)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)

    abs_data = tmp_path / "abs-data"
    abs_data.mkdir()
    monkeypatch.setenv("DEVOPS_CLI_DATA_DIR", str(abs_data))
    reset_settings_cache()
    resolve_data_path(Path(".data/cache"), start_path=repo)
    assert not (abs_data / ".gitignore").exists()
    assert not (repo / ".data" / ".gitignore").exists()

    monkeypatch.delenv("DEVOPS_CLI_DATA_DIR", raising=False)
    reset_settings_cache()
    with reading_untrusted_trees():
        resolve_data_path(Path(".data/cache"), start_path=repo)
    assert not (isolate_user_data_root / ".data" / ".gitignore").exists()


@pytest.mark.parametrize("limit", [None, 3.0])
def test_the_origin_lookup_has_the_limit_of_its_caller(
    tmp_path: Path, process_fake: ProcessFake, limit: float | None
) -> None:
    """Only a caller that somebody waits for gives a short limit (#11839)."""
    (tmp_path / ".git").mkdir()
    reset_repo_caches()

    get_repo_origin_name(tmp_path, **({} if limit is None else {"timeout": limit}))

    assert [call.timeout for call in process_fake.calls] == [
        DEFAULT_SUBPROCESS_TIMEOUT_SECONDS if limit is None else limit
    ]


def test_list_repo_files_of_a_clone_starts_no_token_lookup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The listing of a clone and of its subfolder gives the tracked and the new files, and starts
    only `git ls-files`, so no `gh auth token` starts a keyring daemon in a job (#11116)."""
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    (origin / "sub").mkdir(parents=True)
    (origin / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (origin / "sub" / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
    (origin / "app.py").write_text("x = 1\n", encoding="utf-8")
    (origin / "sub" / "part.py").write_text("x = 2\n", encoding="utf-8")
    author = ("-c", "user.name=example", "-c", "user.email=example@example.com")
    for args in (
        ("init", "-q", "-b", "main"),
        ("add", "."),
        (*author, "commit", "-q", "-m", "first"),
        ("clone", "-q", str(origin), str(clone)),
    ):
        subprocess.run(["git", *args], cwd=origin, check=True, capture_output=True)
    for name in ("new.py", "out.log", "sub/new.py", "sub/out.tmp"):
        (clone / name).write_text("x = 3\n", encoding="utf-8")
    process.reset_github_token()
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    start, started = subprocess.Popen, []

    def record(argv: list[str], *args: Any, **kwargs: Any) -> subprocess.Popen[Any]:
        started.append("ls-files" if "ls-files" in argv else " ".join(argv))
        return start(argv, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", record)

    listed = [
        [path.relative_to(clone).as_posix() for path in list_repo_files(target)]
        for target in (clone, clone / "sub")
    ]

    sub = ["sub/.gitignore", "sub/new.py", "sub/part.py"]
    assert (started, listed) == (
        ["ls-files", "ls-files"],
        [[".gitignore", "app.py", "new.py", *sub], sub],
    )
