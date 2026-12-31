"""Tests for shared rebase conflict settlement with rules before model (#6640)."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import httpx2
import pytest
from pydantic_ai import Agent
from pydantic_ai.exceptions import IncompleteToolCall, ModelHTTPError

from devops_cli.ai import pydantic_ai_bridge
from devops_cli.config.commands import BIN_UV
from devops_cli.config.settings import Settings
from devops_cli.roadmap.phases.conflict_blocks import (
    ConflictedFile,
    ConflictResolution,
    ResolvedBlock,
)
from devops_cli.roadmap.phases.rebase import (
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
# The content of each file by its name. None deletes the file.
type Files = dict[str, bytes | None]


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
    """Rules settle generated docs before calling the model; the model receives the source file with
    `base`, `ours` and `theirs` in a block, and `plan_scope`, without GitHub tokens in its
    environment."""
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
                blocks=(
                    ResolvedBlock(
                        path="src/app.py", block=1, take="text", text="    return 1 + 2\n"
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
    assert "ambiguous source change" in rebased.reason
    assert not rebase_in_progress(repo, operation=OP)


def test_the_plan_scope_and_the_checkout_bound_what_the_step_reads_and_writes(
    tmp_path: Path,
) -> None:
    """The plan scope comes also from an archived change, and the step writes no path outside the
    checkout, in `.git` or through a link (#6640)."""
    from devops_cli.roadmap.phases.rebase import (
        _safe_checkout_target,
        is_archive_path,
        read_plan_scope,
    )

    repo = _init_repo(tmp_path, {"src/keep.py": "old\n"}, issue=9)
    shutil.rmtree(repo / "openspec" / "changes" / "9-sample")
    archived = repo / "openspec" / "changes" / "archive" / "2026-12-05-9-archived"
    archived.mkdir(parents=True)
    (archived / "proposal.md").write_text("Archived scope.", encoding="utf-8")
    assert is_archive_path("openspec/changes/archive/2026-12-05-9-archived/proposal.md")
    assert read_plan_scope(repo, None) == ""
    assert "Archived scope." in read_plan_scope(repo, 9)

    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    (repo / "src" / "link.py").symlink_to(outside)
    assert _safe_checkout_target(repo, "../outside.txt") is None
    assert _safe_checkout_target(repo, ".git/config") is None
    assert _safe_checkout_target(repo, "src/link.py") is None


def _conflict(
    tmp_path: Path, *, base: str, main: str | None, branch: str | None, name: str = "docs/guide.md"
) -> tuple[Path, str]:
    """A checkout of a branch that changes `name`, and the commit of `main` that changes it too."""
    repo = _init_repo(tmp_path, {name: base}, issue=5)
    run_git(repo, "checkout", "-q", "-b", "feat/5-sample")
    _commit_side(repo, "feat/5-sample", {name: branch}, "feat: change")
    onto = _commit_side(repo, "main", {name: main}, "main: change")
    run_git(repo, "checkout", "-q", "feat/5-sample")
    return repo, onto


def _reply(*blocks: tuple[int, str], name: str = "docs/guide.md") -> ConflictResolution:
    return ConflictResolution(
        resolved=True,
        blocks=tuple(
            ResolvedBlock(path=name, block=number, take="text", text=text)
            for number, text in blocks
        ),
    )


def _changed(reply: ConflictResolution, **fields: Any) -> ConflictResolution:
    """`reply` with other `fields` in each of its blocks."""
    blocks = tuple(block.model_copy(update=fields) for block in reply.blocks)
    return reply.model_copy(update={"blocks": blocks})


def test_a_short_conflict_in_a_long_file_needs_only_the_text_of_the_conflict(
    tmp_path: Path,
) -> None:
    """The model gets a file of 5,000 lines one time and gives back one line. The other lines stay,
    with the changes that git merged by itself, also a line of `=` below a heading (#12292)."""
    lines = [f"Line {number}.\n" for number in range(1, 5001)]
    lines[9] = "=======\n"
    ours, theirs, both = list(lines), list(lines), list(lines)
    ours[2499], theirs[2499], both[2499] = "Main text.\n", "Branch text.\n", "Both texts.\n"
    ours[0] = both[0] = "The first line of main.\n"
    theirs[4999] = both[4999] = "The last line of the branch.\n"
    repo, onto = _conflict(
        tmp_path, base="".join(lines), main="".join(ours), branch="".join(theirs)
    )
    fake = ModelFake()
    fake.answer(_reply((1, "Both texts.")))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert (ended.error, ended.reason) == (None, "")
    assert (repo / "docs/guide.md").read_text(encoding="utf-8") == "".join(both)
    assert [call.prompt.count("Line 1234.") for call in fake.sent] == [1]
    assert "block 1 ours" in fake.sent[0].prompt


def test_two_conflicts_of_a_file_each_get_their_own_text(tmp_path: Path) -> None:
    """Each block has a number, and the order of the reply does not matter."""
    middle = "".join(f"Line {number}.\n" for number in range(20))
    repo, onto = _conflict(
        tmp_path,
        base=f"a\n{middle}b\n",
        main=f"a main\n{middle}b main\n",
        branch=f"a branch\n{middle}b branch\n",
    )
    fake = ModelFake()
    fake.answer(_reply((2, "second\n"), (1, "first\n")))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert ended.error is None
    assert (repo / "docs/guide.md").read_text(encoding="utf-8") == f"first\n{middle}second\n"


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        pytest.param(_reply(), "has no text for block 1", id="missing"),
        pytest.param(_reply((1, "x\n"), (2, "y\n")), "Block 2 of", id="unknown"),
        pytest.param(_reply((1, "x\n"), (1, "y\n")), "two times", id="twice"),
        pytest.param(_reply((1, "x\n"), name="../up.md"), "Block 1 of `../up.md`", id="path"),
        pytest.param(_reply((1, "<<<<<<< HEAD\nx\n")), "conflict marker", id="marker"),
        pytest.param(_reply((1, f"x\n{'=' * 32}\ny\n")), "conflict marker", id="separator"),
        pytest.param(
            _changed(_reply((1, "main and branch\n")), take="ours"),
            "takes a side for block 1",
            id="side-and-text",
        ),
    ],
)
def test_a_reply_that_does_not_fit_goes_back_one_time_with_the_reason(
    tmp_path: Path, bad: ConflictResolution, reason: str
) -> None:
    """The model gets the reason and can correct its reply. A second bad reply ends the step."""
    repo, onto = _conflict(tmp_path, base="base\n", main="main\n", branch="branch\n")
    start = run_git(repo, "rev-parse", "HEAD")
    twice_bad = ModelFake()
    twice_bad.answer(bad)

    stopped = rebase_or_abort(repo, onto, operation=OP, model=twice_bad, issue=5)

    assert (stopped.conflict, twice_bad.call_count) == (True, 2)
    assert "No rule and no model settled the conflict" in stopped.reason
    assert reason in stopped.reason
    assert run_git(repo, "rev-parse", "HEAD") == start

    corrected = ModelFake()
    corrected.answer(bad, _reply((1, "main and branch\n")))
    settled = rebase_or_abort(repo, onto, operation=OP, model=corrected, issue=5)

    assert (settled.reason, corrected.call_count) == ("", 2)
    assert reason in str(corrected.sent[1].messages[-1])
    assert (repo / "docs/guide.md").read_text(encoding="utf-8") == "main and branch\n"


def _take(side: Literal["ours", "theirs"], *names: str) -> ConflictResolution:
    """A reply that takes `side` for the one block of each file of `names`."""
    return ConflictResolution(
        resolved=True,
        blocks=tuple(ResolvedBlock(path=name, block=1, take=side, text="") for name in names),
    )


@pytest.mark.parametrize(
    ("main", "branch", "held_by"),
    [
        pytest.param(None, "branch\n", ["base", "theirs"], id="deleted-on-main"),
        pytest.param("main\n", None, ["base", "ours"], id="deleted-on-the-branch"),
    ],
)
@pytest.mark.parametrize("side", ["ours", "theirs"])
def test_a_file_that_one_side_deleted_is_deleted_or_kept(
    tmp_path: Path,
    main: str | None,
    branch: str | None,
    held_by: list[str],
    side: Literal["ours", "theirs"],
) -> None:
    """The model learns which sides hold the file, and takes one of them with no text."""
    repo, onto = _conflict(tmp_path, base="base\n", main=main, branch=branch)
    fake = ModelFake()
    fake.answer(_take(side, "docs/guide.md"))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    guide = repo / "docs/guide.md"
    assert (ended.error, ended.reason) == (None, "")
    assert json.loads(fake.sent[0].prompt)["conflicts"][0]["held_by"] == held_by
    kept = guide.read_text(encoding="utf-8") if guide.exists() else None
    assert kept == {"ours": main, "theirs": branch}[side]


def _sides(tmp_path: Path, base: Files, main: Files, branch: Files) -> tuple[Path, str]:
    """A checkout of a branch, and the commit of `main` that it conflicts with. A value of None
    deletes the file."""
    repo = _init_repo(tmp_path, {}, issue=5)

    def commit(files: Files, message: str) -> None:
        for name, content in files.items():
            if content is None:
                run_git(repo, "--literal-pathspecs", "rm", "-q", "--", name)
                continue
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_bytes(content)
        run_git(repo, "add", "-A")
        run_git(repo, "commit", "-q", "-m", message)

    commit(base, "chore: files")
    run_git(repo, "checkout", "-q", "-b", "feat/5-sample")
    commit(branch, "feat: change")
    run_git(repo, "checkout", "-q", "main")
    commit(main, "main: change")
    onto = run_git(repo, "rev-parse", "HEAD")
    run_git(repo, "checkout", "-q", "feat/5-sample")
    return repo, onto


_TEXT = b"".join(b"Line %d.\n" % number for number in range(20))


@pytest.mark.parametrize(
    ("base", "main", "branch", "asked", "side", "result"),
    [
        pytest.param(
            {"d/one.txt": _TEXT, "d/two.txt": b"2\n" + _TEXT, "s.txt": b"s\n"},
            {
                **{"d/one.txt": None, "d/two.txt": None, "s.txt": b"main\n"},
                **{"e/one.txt": _TEXT, "e/two.txt": b"2\n" + _TEXT},
            },
            {"d/new.txt": b"new\n", "s.txt": b"branch\n"},
            ["e/new.txt", "s.txt"],
            "theirs",
            {"e/new.txt": b"new\n", "s.txt": b"branch\n", "d/new.txt": None},
            id="new-file-in-a-renamed-folder",
        ),
        pytest.param(
            {"a.txt": _TEXT},
            {"a.txt": None, "b.txt": _TEXT},
            {"a.txt": None},
            ["b.txt"],
            "ours",
            {"b.txt": _TEXT},
            id="renamed-on-main-and-deleted",
        ),
        pytest.param(
            {"empty.py": b""},
            {"empty.py": None},
            {"empty.py": b"X = 1\n"},
            ["empty.py"],
            "theirs",
            {"empty.py": b"X = 1\n"},
            id="empty-file-deleted-on-main",
        ),
        pytest.param(
            {"a.txt": _TEXT},
            {"a.txt": None},
            {"a.txt": b""},
            ["a.txt"],
            "theirs",
            {"a.txt": b""},
            id="emptied-and-kept",
        ),
    ],
)
def test_a_conflict_that_is_not_in_the_text_is_one_block_with_the_file(
    tmp_path: Path,
    base: Files,
    main: Files,
    branch: Files,
    asked: list[str],
    side: Literal["ours", "theirs"],
    result: Files,
) -> None:
    """git merges the text of such a file with no conflict, and the model decides about the file."""
    repo, onto = _sides(tmp_path, base, main, branch)
    fake = ModelFake()
    fake.answer(_take(side, *asked))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert (ended.error, ended.reason) == (None, "")
    assert [file["path"] for file in json.loads(fake.sent[0].prompt)["conflicts"]] == asked
    found = {
        name: (repo / name).read_bytes() if (repo / name).exists() else None for name in result
    }
    assert found == result


@pytest.mark.parametrize(
    ("base", "main", "branch", "reply", "result"),
    [
        pytest.param(
            b"a\r\n" + _TEXT.replace(b"\n", b"\r\n"),
            b"main\r\n" + _TEXT.replace(b"\n", b"\r\n"),
            b"branch\r\n" + _TEXT.replace(b"\n", b"\r\n"),
            "both\n",
            b"both\r\n" + _TEXT.replace(b"\n", b"\r\n"),
            id="crlf",
        ),
        pytest.param(
            b"a\n" + _TEXT + b"caf\xe9\rx\n",
            b"main\n" + _TEXT + b"caf\xe9\rx\n",
            b"branch\n" + _TEXT + b"caf\xe9\rx\n",
            "both",
            b"both\n" + _TEXT + b"caf\xe9\rx\n",
            id="no-utf-8",
        ),
        pytest.param(b"1.0", b"1.1", b"1.2", "1.3\n", b"1.3", id="no-newline-at-the-end"),
        pytest.param(b"1.0", b"1.1", b"1.2\n", "1.3", b"1.3\n", id="a-newline-on-one-side"),
        pytest.param(
            b"a\n",
            b"main\n",
            b"branch\n",
            f"Title\n{'=' * 31}\n",
            f"Title\n{'=' * 31}\n".encode(),
            id="a-title-with-a-line",
        ),
        pytest.param(
            f"T\n{'=' * 32}\nold\n".encode(),
            f"T\n{'=' * 32}\nmain\n".encode(),
            f"T\n{'=' * 32}\nbranch\n".encode(),
            f"{'=' * 32}\nboth\n",
            f"T\n{'=' * 32}\n{'=' * 32}\nboth\n".encode(),
            id="a-line-as-long-as-a-marker",
        ),
        pytest.param(
            b"a\n" + _TEXT,
            b"main\n" + _TEXT,
            b"branch\r\n" + _TEXT,
            "both\n",
            b"both\n" + _TEXT,
            id="crlf-on-the-branch-only",
        ),
    ],
)
def test_the_bytes_outside_the_blocks_and_the_line_ends_stay(
    tmp_path: Path, base: bytes, main: bytes, branch: bytes, reply: str, result: bytes
) -> None:
    """The step writes the bytes that git merged, and the text of the reply gets the line ends of
    the file."""
    name = "docs/guide.md"
    repo, onto = _sides(tmp_path, {name: base}, {name: main}, {name: branch})
    fake = ModelFake()
    fake.answer(_reply((1, reply)))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert (ended.error, ended.reason) == (None, "")
    assert (repo / name).read_bytes() == result


def test_the_request_shows_the_same_conflict_as_the_rebase(tmp_path: Path) -> None:
    """The rebase uses the histogram diff. The myers diff merges these three texts with no
    conflict, and then the step has no block for a file that git left in conflict."""
    name = "src/app.py"
    f40, f0 = "def f40():\n    x = 1\n    y = 2\n", "def f0():\n    x = 1\n    y = 2\n"
    f95, end = "def f95():\n", "    x = 1\n    return x\n\n"
    back = "    return x\n\n"
    base = f40 + back + f0 + back + f95 + end
    main = f40 + "def f60():\n" + end + back + f0 + "def f86():\n" + end + back
    main += f95 + "def f1():\n" + end + end
    branch = f40 + back + f0 + "    return x\n    y = 16\n" + f95 + end
    repo, onto = _sides(
        tmp_path, {name: base.encode()}, {name: main.encode()}, {name: branch.encode()}
    )
    fake = ModelFake()
    fake.answer(_take("ours", name))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert (ended.error, ended.reason) == (None, "")
    text = json.loads(fake.sent[0].prompt)["conflicts"][0]["text"]
    assert text.startswith(f40)
    assert (repo / name).read_text(encoding="utf-8") == main


def test_a_file_of_a_rule_that_main_deleted_goes_with_a_source_conflict(tmp_path: Path) -> None:
    """git cannot add a path that the rule deleted, so the step adds only the files that stay."""
    page, source = "docs/CLI_REFERENCE.md", "src/app.py"
    repo, onto = _sides(
        tmp_path,
        {page: b"base\n", source: b"base\n"},
        {page: None, source: b"main\n"},
        {page: b"branch\n", source: b"branch\n"},
    )
    fake = ModelFake()
    fake.answer(_reply((1, "both\n"), name=source))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert (ended.error, ended.reason, ended.taken) == (None, "", (page,))
    assert not (repo / page).exists()
    assert (repo / source).read_bytes() == b"both\n"


@pytest.mark.parametrize(
    ("base", "main", "branch", "reason"),
    [
        pytest.param(
            {"a.txt": b"a\n" + _TEXT},
            {"a.txt": None, "b.txt": b"main\n" + _TEXT},
            {"a.txt": None, "c.txt": b"branch\n" + _TEXT},
            "a.txt renamed to b.txt in HEAD and to c.txt in REBASE_HEAD",
            id="two-new-names",
        ),
        pytest.param(
            {"a.txt": b"a\n" + _TEXT},
            {"a.txt": None, "b.txt": b"main\n" + _TEXT},
            {"a.txt": b"branch\n" + _TEXT, "b.txt": b"new\n"},
            "rename of a.txt -> b.txt has content conflicts AND collides with another path",
            id="new-name-in-use",
        ),
        pytest.param(
            {"n/a.txt": b"a\n"},
            {"n/a.txt": None, "n": b"main\n"},
            {"n/a.txt": b"branch\n"},
            "directory in the way of n from HEAD",
            id="file-of-main-against-folder",
        ),
        pytest.param(
            {"n": b"a\n"},
            {"n": None, "n/a.txt": b"main\n"},
            {"n": b"branch\n"},
            "directory in the way of n from REBASE_HEAD",
            id="file-of-branch-against-folder",
        ),
    ],
)
def test_a_conflict_whose_stages_do_not_hold_the_sides_stops_with_the_message_of_git(
    tmp_path: Path, base: Files, main: Files, branch: Files, reason: str
) -> None:
    """git puts a text with its own markers, or a name such as `n~HEAD`, into the stages of these
    conflicts, so a side of a block would go into the commit with them."""
    repo, onto = _sides(tmp_path, base, main, branch)
    fake = ModelFake()

    rebased = rebase_or_abort(repo, onto, operation=OP, model=fake, issue=5)

    assert (rebased.conflict, fake.call_count) == (True, 0)
    assert reason in rebased.reason


def test_a_file_name_is_no_pattern_for_git(tmp_path: Path) -> None:
    """To delete `[a].txt` leaves the file `a.txt`, which the pattern of git also names."""
    repo, onto = _sides(
        tmp_path,
        {"[a].txt": b"base\n", "a.txt": b"other\n"},
        {"[a].txt": None},
        {"[a].txt": b"branch\n"},
    )
    fake = ModelFake()
    fake.answer(_take("ours", "[a].txt"))

    ended = rebase_onto(repo, onto, lambda _argv: None, operation=OP, model=fake, issue=5)

    assert (ended.error, ended.reason) == (None, "")
    assert not (repo / "[a].txt").exists()
    assert (repo / "a.txt").read_bytes() == b"other\n"


def test_a_binary_conflict_stops_with_the_reason_of_git_and_no_model_call(tmp_path: Path) -> None:
    """git merges no binary file, so the step has no block to ask for."""
    repo, onto = _conflict(tmp_path, base="a\0b\n", main="a\0m\n", branch="a\0c\n")
    fake = ModelFake()

    rebased = rebase_or_abort(repo, onto, operation=OP, model=fake, issue=5)

    assert (rebased.conflict, fake.call_count) == (True, 0)
    assert "Cannot merge binary files" in rebased.reason


def test_a_conflict_with_no_model_says_so(tmp_path: Path) -> None:
    """A caller with no model gets the reason with the conflicted file."""
    repo, onto = _conflict(tmp_path, base="base\n", main="main\n", branch="branch\n")

    rebased = rebase_or_abort(repo, onto, operation=OP, issue=5)

    assert rebased.conflict
    assert "the step has no model" in rebased.reason


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        pytest.param(
            IncompleteToolCall("Model token limit (64000) exceeded while generating a tool call"),
            "Model token limit (64000) exceeded",
            id="output-limit",
        ),
        pytest.param(
            ModelHTTPError(503, "devops-coder", None),
            "The conflict resolver's model call failed",
            id="failed-call",
        ),
    ],
)
def test_a_failed_model_call_gives_its_cause_as_the_reason(
    tmp_path: Path, error: Exception, reason: str
) -> None:
    """The report of a stop names the output limit or the failed call, not only the conflict."""
    repo, onto = _conflict(tmp_path, base="base\n", main="main\n", branch="branch\n")
    fake = ModelFake()
    fake.answer(error)

    rebased = rebase_or_abort(repo, onto, operation=OP, model=fake, issue=5)

    assert rebased.conflict
    assert reason in rebased.reason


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
        resolution = resolve_stop_with_model(model, [ConflictedFile(path="src/app.py")], "")

    assert (resolution.resolved, len(sent), clock.waits) == (True, 2, [60.0])
