"""Clone-backed `GitHubRoadmapStore.path_changed_at` tests (#9209)."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from devops_cli.roadmap.run import _run_refine_adapter
from devops_cli.roadmap.stores.github_store import GitHubRoadmapStore

pytestmark = pytest.mark.live("git")


def _git(repo: Path, *args: str, date: str | None = None) -> None:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Test Author")
    env.setdefault("GIT_AUTHOR_EMAIL", "test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Test Committer")
    env.setdefault("GIT_COMMITTER_EMAIL", "test@example.com")
    if date is not None:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True)


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    return path


def test_path_changed_at_from_clone_reads_newest_commit_without_gh(tmp_path: Path) -> None:
    """With a clone path, `path_changed_at` reads the committer time of the newest commit on
    `path` from git and runs zero `gh` commands (#9209)."""
    repo = _init_repo(tmp_path / "repo")
    target = repo / "src" / "app.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("v1\n", encoding="utf-8")
    _git(repo, "add", "src/app.py")
    _git(repo, "commit", "-m", "first", date="2026-12-01T10:00:00+00:00")

    target.write_text("v2\n", encoding="utf-8")
    _git(repo, "add", "src/app.py")
    _git(repo, "commit", "-m", "second", date="2026-12-05T15:30:00+00:00")

    gh_calls: list[list[str]] = []

    def fail_gh(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        gh_calls.append(list(args))
        raise AssertionError("gh runner must not be called when clone_path is set")

    store = GitHubRoadmapStore("owner/repo", runner=fail_gh, clone_path=repo)

    assert store.path_changed_at("src/app.py") == datetime(2026, 12, 5, 15, 30, 0, tzinfo=UTC)
    assert store.path_changed_at("does/not/exist.py") is None
    assert gh_calls == []


def test_path_changed_at_no_clone_reads_github_commits_listing() -> None:
    """Without a clone path, `path_changed_at` keeps the GitHub commits listing fallback (#9209)."""
    seen: list[list[str]] = []

    def fake_gh(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.append(list(args))
        payload = [{"commit": {"committer": {"date": "2026-12-08T12:00:00Z"}}}]
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(payload), stderr="")

    store = GitHubRoadmapStore("owner/repo", runner=fake_gh)

    result = store.path_changed_at("src/app.py")
    assert result == datetime(2026, 12, 8, 12, 0, 0, tzinfo=UTC)
    assert len(seen) == 1
    assert "commits?path=src%2Fapp.py&per_page=1" in " ".join(seen[0])


def test_path_changed_at_literal_pathspec_treats_wildcards_literally(tmp_path: Path) -> None:
    """`path_changed_at` passes `--literal-pathspecs` so `*` in a path is matched literally (#9209)."""
    repo = _init_repo(tmp_path / "repo")
    literal = repo / "a*b.txt"
    wildcard_match = repo / "axxb.txt"

    literal.write_text("literal\n", encoding="utf-8")
    _git(repo, "add", "a*b.txt")
    _git(repo, "commit", "-m", "literal", date="2026-12-02T08:00:00+00:00")

    wildcard_match.write_text("other\n", encoding="utf-8")
    _git(repo, "add", "axxb.txt")
    _git(repo, "commit", "-m", "wildcard", date="2026-12-09T09:00:00+00:00")

    store = GitHubRoadmapStore("owner/repo", clone_path=repo)

    assert store.path_changed_at("a*b.txt") == datetime(2026, 12, 2, 8, 0, 0, tzinfo=UTC)
    assert store.path_changed_at("a*z.txt") is None


def test_path_changed_at_cache_runs_git_log_once_per_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Repeated `path_changed_at` calls for the same path hit `_path_changes` and run one `git log` (#9209)."""
    import devops_cli.core.process as process_mod

    repo = _init_repo(tmp_path / "repo")
    (repo / "file.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "file.py")
    _git(repo, "commit", "-m", "init", date="2026-12-04T06:00:00+00:00")

    orig_run = process_mod.run_subprocess
    git_log_calls = 0

    def spy_run(cmd: Any, **kwargs: Any) -> Any:
        nonlocal git_log_calls
        if "log" in cmd:
            git_log_calls += 1
        return orig_run(cmd, **kwargs)

    monkeypatch.setattr(process_mod, "run_subprocess", spy_run)
    store = GitHubRoadmapStore("owner/repo", clone_path=repo)

    first = store.path_changed_at("file.py")
    second = store.path_changed_at("file.py")

    assert first == second == datetime(2026, 12, 4, 6, 0, 0, tzinfo=UTC)
    assert git_log_calls == 1


def test_refine_adapter_attaches_clone_path_to_github_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`_run_refine_adapter` gives its `source` clone to `GitHubRoadmapStore` before `plan_refine` (#9209)."""
    import devops_cli.roadmap.run as run_mod

    store = GitHubRoadmapStore("owner/repo")
    observed_clone: list[Path | None] = []

    class _DummyPlan:
        queue: tuple[int, ...] = ()

    class _DummyWriter:
        readied_count = 0

        def __init__(self, *_a: Any, **_kw: Any) -> None:
            pass

        def write_waiting(self, _plan: Any) -> None:
            pass

        def end(self) -> None:
            pass

        def raise_for_failures(self) -> None:
            pass

    def fake_plan_refine(passed_store: Any, **kwargs: Any) -> _DummyPlan:
        observed_clone.append(passed_store.clone_path)
        return _DummyPlan()

    monkeypatch.setattr(run_mod, "plan_refine", fake_plan_refine)
    monkeypatch.setattr(run_mod, "RefineWriter", _DummyWriter)
    monkeypatch.setattr(run_mod, "_current_actor", lambda _s: "bot")

    clone = tmp_path / "refine-clone"
    clone.mkdir()
    _run_refine_adapter(store, repo="owner/repo", clone_path=clone)

    assert observed_clone == [clone]
