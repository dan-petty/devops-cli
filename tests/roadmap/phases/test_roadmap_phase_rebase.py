"""Tests for shared rebase conflict settlement with rules before model (#6640)."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Sequence
from pathlib import Path

import httpx2
import pytest
from pydantic_ai import Agent

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.config.commands import BIN_UV
from devops_cli.config.settings import Settings
from devops_cli.roadmap.phases.rebase import (
    ConflictResolution,
    ConflictSide,
    ResolvedConflictFile,
    rebase_in_progress,
    rebase_onto,
    rebase_or_abort,
    resolve_stop_with_model,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.model import ModelFake
from tests.support.git_calls import git as run_git
from tests.support.llm_stream_fakes import serve_llm

pytestmark = pytest.mark.live("git")

OP = "test.rebase"


def _init_repo(tmp_path: Path, files: dict[str, str], *, issue: int = 1) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git(repo, "init", "-q", "-b", "main")
    run_git(repo, "config", "user.email", "bot@example.com")
    run_git(repo, "config", "user.name", "Bot")
    change = repo / "openspec" / "changes" / f"{issue}-sample"
    change.mkdir(parents=True)
    (change / "proposal.md").write_text("## Why\nSample change.\n", encoding="utf-8")
    (change / "tasks.md").write_text(
        "## 1. Scope\n- [ ] 1.1 Edit `src/app.py`.\n", encoding="utf-8"
    )
    for rel, text in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "-m", "chore: base")
    return repo


def _commit_side(repo: Path, branch: str, files: dict[str, str | None], message: str) -> str:
    run_git(repo, "checkout", "-q", branch)
    for rel, text in files.items():
        target = repo / rel
        if text is None:
            if target.exists():
                target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "-m", message)
    return run_git(repo, "rev-parse", "HEAD")


def test_rules_run_before_model_and_skip_model_for_docs_lock_and_archive(tmp_path: Path) -> None:
    """Generated docs, `uv.lock`, and archive paths settle deterministically with zero model calls."""
    repo = _init_repo(
        tmp_path,
        {
            "docs/CLI_REFERENCE.md": "base doc\n",
            "uv.lock": "version = 1\n",
            "openspec/changes/archive/2026-01-01-9-old/tasks.md": "- [x] old\n",
        },
    )
    run_git(repo, "checkout", "-q", "-b", "feat/1-sample")
    _commit_side(
        repo,
        "feat/1-sample",
        {
            "docs/CLI_REFERENCE.md": "branch doc\n",
            "uv.lock": "branch lock\n",
            "openspec/changes/archive/2026-01-01-9-old/tasks.md": "- [ ] branch\n",
        },
        "feat: branch changes",
    )
    onto = _commit_side(
        repo,
        "main",
        {
            "docs/CLI_REFERENCE.md": "main doc\n",
            "uv.lock": "main lock\n",
            "openspec/changes/archive/2026-01-01-9-old/tasks.md": "- [x] main\n",
        },
        "chore: main updates",
    )
    run_git(repo, "checkout", "-q", "feat/1-sample")
    ran: list[list[str]] = []

    def generate(argv: Sequence[str]) -> None:
        ran.append(list(argv))
        if argv == [BIN_UV, "lock"]:
            (repo / "uv.lock").write_text("regenerated lock\n", encoding="utf-8")

    fake = ModelFake()
    ended = rebase_onto(repo, onto, generate, operation=OP, model=fake, issue=1)

    assert ended.started
    assert ended.error is None
    assert fake.sent == []
    assert [BIN_UV, "lock"] in ran
    assert (repo / "docs/CLI_REFERENCE.md").read_text(encoding="utf-8") == "main doc\n"
    assert (repo / "uv.lock").read_text(encoding="utf-8") == "regenerated lock\n"
    assert (repo / "openspec/changes/archive/2026-01-01-9-old/tasks.md").read_text(
        encoding="utf-8"
    ) == "- [x] main\n"


def test_mixed_conflict_sends_only_source_file_with_sides_and_plan_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rules settle generated docs before calling the model; the model receives `base`, `ours`,
    `theirs`, and `plan_scope` for the source file without GitHub tokens in its environment."""
    repo = _init_repo(
        tmp_path,
        {
            "docs/CLI_REFERENCE.md": "base doc\n",
            "src/app.py": "def val():\n    return 0\n",
        },
        issue=42,
    )
    run_git(repo, "checkout", "-q", "-b", "feat/42-sample")
    _commit_side(
        repo,
        "feat/42-sample",
        {
            "docs/CLI_REFERENCE.md": "branch doc\n",
            "src/app.py": "def val():\n    return 2\n",
        },
        "feat: return 2",
    )
    onto = _commit_side(
        repo,
        "main",
        {
            "docs/CLI_REFERENCE.md": "main doc\n",
            "src/app.py": "def val():\n    return 1\n",
        },
        "main: return 1",
    )
    run_git(repo, "checkout", "-q", "feat/42-sample")
    monkeypatch.setenv("GH_TOKEN", "ghp_parent_token")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_parent_github")
    seen_env: list[dict[str, str]] = []

    def answer(prompt: str) -> str:
        seen_env.append(dict(os.environ))
        payload = json.dumps(
            ConflictResolution(
                resolved=True,
                files=(
                    ResolvedConflictFile(
                        path="src/app.py",
                        content="def val():\n    return 1 + 2\n",
                    ),
                ),
            ).model_dump()
        )
        return payload

    fake = ModelFake()
    fake.route(lambda _p: True, answer)

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=42)

    assert ended.started
    assert ended.error is None
    assert len(fake.sent) == 1
    sent_prompt = fake.sent[0].prompt
    assert "src/app.py" in sent_prompt
    assert "docs/CLI_REFERENCE.md" not in sent_prompt
    assert "return 0" in sent_prompt  # base
    assert "return 1" in sent_prompt  # ours (onto)
    assert "return 2" in sent_prompt  # theirs (branch commit)
    assert "Sample change." in sent_prompt  # plan scope
    assert seen_env
    assert "GH_TOKEN" not in seen_env[0]
    assert "GITHUB_TOKEN" not in seen_env[0]
    assert (repo / "src/app.py").read_text(encoding="utf-8") == "def val():\n    return 1 + 2\n"


def test_unsettled_model_conflict_aborts_and_returns_conflict(tmp_path: Path) -> None:
    """When the model returns `resolved=False`, `rebase_or_abort` aborts and reports `conflict`."""
    repo = _init_repo(tmp_path, {"src/app.py": "base\n"}, issue=7)
    run_git(repo, "checkout", "-q", "-b", "feat/7-sample")
    _commit_side(repo, "feat/7-sample", {"src/app.py": "branch\n"}, "feat: change")
    onto = _commit_side(repo, "main", {"src/app.py": "main\n"}, "main: change")
    run_git(repo, "checkout", "-q", "feat/7-sample")

    fake = ModelFake()
    fake.answer(ConflictResolution(resolved=False, reason="ambiguous source change"))

    rebased = rebase_or_abort(repo, onto, operation=OP, model=fake, issue=7)

    assert rebased.conflict is True
    assert "src/app.py" in rebased.reason
    assert not rebase_in_progress(repo, operation=OP)


def test_rebase_resolution_guards_and_delete_apply(tmp_path: Path) -> None:
    """Covers archive scope, traversal/marker/release validation, delete resolution, and plan scope (#6640)."""
    from devops_cli.roadmap.phases.rebase import (
        _apply_resolution,
        _safe_checkout_target,
        _validated_resolution,
        is_archive_path,
        read_plan_scope,
    )

    repo = _init_repo(tmp_path, {"src/remove.py": "old\n"}, issue=9)
    shutil.rmtree(repo / "openspec" / "changes" / "9-sample")
    archived = repo / "openspec" / "changes" / "archive" / "2026-12-05-9-archived"
    archived.mkdir(parents=True)
    (archived / "proposal.md").write_text("Archived scope.", encoding="utf-8")
    assert is_archive_path("openspec/changes/archive/2026-12-05-9-archived/proposal.md")
    assert read_plan_scope(repo, None) == ""
    assert "Archived scope." in read_plan_scope(repo, 9)

    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    link = repo / "src" / "link.py"
    link.symlink_to(outside)
    assert _safe_checkout_target(repo, "../outside.txt") is None
    assert _safe_checkout_target(repo, ".git/config") is None
    assert _safe_checkout_target(repo, "src/link.py") is None

    assert (
        _validated_resolution(
            ["src/a.py"],
            ConflictResolution(
                resolved=True,
                files=(ResolvedConflictFile(path="pyproject.toml", content="bad"),),
            ),
        )
        is None
    )
    assert (
        _validated_resolution(
            ["src/a.py"],
            ConflictResolution(
                resolved=True,
                files=(ResolvedConflictFile(path="src/a.py", content="<<<<<<< HEAD\nx\n"),),
            ),
        )
        is None
    )
    assert (
        _apply_resolution(
            repo,
            ["src/remove.py"],
            ConflictResolution(
                resolved=True,
                files=(ResolvedConflictFile(path="../escape.py", content="x"),),
            ),
            operation=OP,
        )
        is False
    )
    assert _apply_resolution(
        repo,
        ["src/remove.py"],
        ConflictResolution(
            resolved=True,
            files=(ResolvedConflictFile(path="src/remove.py", content=None),),
        ),
        operation=OP,
    )
    assert not (repo / "src/remove.py").exists()


def test_the_conflict_resolver_waits_for_the_request_limit_of_the_gateway(
    web: WebFake, clock: ClockFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A call of the resolver that gets HTTP 429 goes again after `retry-after`, and the resolver
    gives the resolution of the next reply (#11247)."""
    monkeypatch.setattr(pydantic_ai_bridge, "get_ai_api_key", lambda _settings: "sk-test")
    message = {"role": "assistant", "content": json.dumps({"resolved": True, "reason": "merged"})}
    whole = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "devops-coder",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
    }
    answers = iter(
        (
            httpx2.Response(
                429, headers={"retry-after": "60"}, json={"error": {"message": "full"}}
            ),
            httpx2.Response(200, json=whole),
        )
    )
    sent = serve_llm(web, lambda _request: next(answers))
    settings = Settings()
    settings.ai.provider = "gateway"
    settings.ai.gateway_url = "http://gateway.example.com:4000"
    model = pydantic_ai_bridge.resolve_pydantic_ai_model("devops-coder", settings=settings)

    with Agent.using_sleep(clock.sleep_async):
        resolution = resolve_stop_with_model(model, [ConflictSide(path="src/app.py")], "")

    assert resolution is not None
    assert (resolution.resolved, len(sent), clock.waits) == (True, 2, [60.0])
