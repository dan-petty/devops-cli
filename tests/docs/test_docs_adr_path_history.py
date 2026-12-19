"""Tests for the ADR code-span path Status History check (`adr-path-history`, #8473)."""

from __future__ import annotations

import ast
import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from devops_cli.docs.adr_path_history import main as adr_path_history_main
from tests.support.paths import REPO_ROOT

pytestmark = pytest.mark.live("git")


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _init_repo(tmp_path: Path, adr_text: str, tracked_files: dict[str, str]) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    (repo / "docs" / "adr").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    adr_path = repo / "docs" / "adr" / "0099-sample-record.md"
    adr_path.write_text(adr_text, encoding="utf-8")
    for rel, content in tracked_files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo, adr_path


def _adr_text(*, status: str = "accepted", path_line: str = "Uses `tests/old.py`.") -> str:
    return (
        f"---\nstatus: {status}\ndate: 2026-12-01\ndecision-makers: [owner]\n---\n\n"
        f"# Sample decision\n\n{path_line}\n\n"
        "## Considered Options\n\n- **Option A**: chosen.\n\n"
        "## Status History\n\n2026-12-01: Accepted.\n"
    )


def _run_check(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *extra: str,
    base_ref_env: str = "",
) -> tuple[int, str]:
    if base_ref_env:
        monkeypatch.setenv("GITHUB_BASE_REF", base_ref_env)
    else:
        monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    code = adr_path_history_main(["--root", str(repo), *extra])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_rename_without_status_history_line_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    _git(repo, "mv", "tests/old.py", "tests/new.py")

    code, output = _run_check(repo, monkeypatch, capsys)

    assert code == 1
    assert "0099-sample-record.md" in output
    assert "tests/old.py" in output
    assert len(output.strip().splitlines()) == 1


def test_rename_with_status_history_line_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, adr_path = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    _git(repo, "mv", "tests/old.py", "tests/new.py")
    adr_path.write_text(
        adr_path.read_text(encoding="utf-8")
        + "2026-12-06: Fact out of date: `tests/old.py` moved to `tests/new.py` (#1).\n",
        encoding="utf-8",
    )
    _git(repo, "add", str(adr_path.relative_to(repo)))

    code, output = _run_check(repo, monkeypatch, capsys)

    assert (code, output) == (0, "")


def test_added_body_line_outside_status_history_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, adr_path = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    _git(repo, "mv", "tests/old.py", "tests/new.py")
    updated = adr_path.read_text(encoding="utf-8").replace(
        "Uses `tests/old.py`.",
        "Uses `tests/old.py`.\nNote: moved to `tests/new.py`.",
    )
    adr_path.write_text(updated, encoding="utf-8")
    _git(repo, "add", str(adr_path.relative_to(repo)))

    code, output = _run_check(repo, monkeypatch, capsys)

    assert code == 1
    assert "0099-sample-record.md" in output


def test_deletion_without_status_history_line_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    _git(repo, "rm", "-q", "tests/old.py")

    code, output = _run_check(repo, monkeypatch, capsys)

    assert code == 1
    assert "0099-sample-record.md" in output
    assert "tests/old.py" in output


@pytest.mark.parametrize(
    ("path_line", "code"),
    [
        ("Uses `tests/o*.py`.", 1),
        ("Uses `tests/old.py` *(target)*.", 0),
        ("Uses no path.\n\n```text\n`tests/old.py`\n```", 0),
    ],
    ids=["glob", "target-mark", "fenced-block"],
)
def test_the_body_alone_decides_which_span_is_broken(
    path_line: str,
    code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify a glob that matches nothing after the deletion fails, and a marked span or a span of
    a fenced block does not."""
    repo, _ = _init_repo(
        tmp_path, _adr_text(path_line=path_line), {"tests/old.py": "x = 1\n", "tests/a.txt": "a\n"}
    )
    _git(repo, "rm", "-q", "tests/old.py")

    assert _run_check(repo, monkeypatch, capsys)[0] == code


def test_path_absent_at_base_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _init_repo(
        tmp_path,
        _adr_text(path_line="Uses `tests/gone.py`."),
        {"tests/other.py": "x = 1\n"},
    )
    _git(repo, "rm", "-q", "tests/other.py")

    code, output = _run_check(repo, monkeypatch, capsys)

    assert (code, output) == (0, "")


def test_proposed_adr_does_not_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _init_repo(tmp_path, _adr_text(status="proposed"), {"tests/old.py": "x = 1\n"})
    _git(repo, "mv", "tests/old.py", "tests/new.py")

    code, output = _run_check(repo, monkeypatch, capsys)

    assert (code, output) == (0, "")


@pytest.mark.parametrize("use_env", [False, True])
def test_base_option_and_github_base_ref_read_commit_range(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    use_env: bool,
) -> None:
    repo, _ = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    base_sha = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", "feat/move")
    _git(repo, "mv", "tests/old.py", "tests/new.py")
    _git(repo, "commit", "-q", "-m", "rename file")

    code, output = _run_check(
        repo,
        monkeypatch,
        capsys,
        *([] if use_env else ["--base", base_sha]),
        base_ref_env="main" if use_env else "",
    )

    assert code == 1
    assert "0099-sample-record.md" in output
    assert "tests/old.py" in output


# ── The hook imports only what it needs (#9305, #9306) ─────────────────────────────────────────

_CHILD_TIMEOUT_SECONDS = 120
_HEAVY_MODULES = (
    "devops_cli.docs.generator",
    "devops_cli.main",
    "devops_cli.docs.path_collector",
    "devops_cli.config.settings",
    "devops_cli.roadmap.adr",
)


def _loaded_after(code: str, watched: tuple[str, ...] = _HEAVY_MODULES) -> list[str]:
    """The `watched` modules that a fresh interpreter has loaded after it ran `code`."""
    script = (
        f"import sys\n{code}\nprint(sorted(name for name in {watched!r} if name in sys.modules))"
    )
    proc = subprocess.run(
        [sys.executable, "-P", "-c", script],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")},
        check=True,
        capture_output=True,
        text=True,
        timeout=_CHILD_TIMEOUT_SECONDS,
    )
    loaded: list[str] = ast.literal_eval(proc.stdout.strip().splitlines()[-1])
    return loaded


@pytest.mark.live("python")
def test_importing_the_hook_module_loads_no_generator_or_cli() -> None:
    """Verify the import of the hook module loads neither the doc generator nor the CLI, nor the
    modules that the check reads only when a path is deleted."""
    assert _loaded_after("import devops_cli.docs.adr_path_history") == []


_HOOK_WATCHED = (
    "devops_cli.docs.generator",
    "devops_cli.main",
    "devops_cli.docs.path_collector",
    "devops_cli.config.settings",
    "devops_cli.roadmap.adr",
    "markdown_it",
    "httpx2",
)


def _run_hook(repo: Path, tmp_path: Path) -> tuple[int, list[str], bool]:
    """Run the hook as pre-commit runs it, as `__main__` in a fresh interpreter, and return its exit
    code, the `_HOOK_WATCHED` modules that it loaded and whether it started `gh`."""
    marker = tmp_path / "gh-started"
    stub = tmp_path / "bin" / "gh"
    stub.parent.mkdir(exist_ok=True)
    stub.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
    stub.chmod(0o755)
    script = (
        "import runpy, sys\n"
        f"sys.argv = ['adr_path_history', '--root', {str(repo)!r}]\n"
        "code = 0\n"
        "try:\n"
        "    runpy.run_module('devops_cli.docs.adr_path_history', run_name='__main__')\n"
        "except SystemExit as stop:\n"
        "    code = stop.code\n"
        f"print((code, sorted(name for name in {_HOOK_WATCHED!r} if name in sys.modules)))\n"
    )
    dropped = {"GH_TOKEN", "GITHUB_TOKEN", "GITHUB_BASE_REF", "OTEL_SDK_DISABLED"}
    env = {name: value for name, value in os.environ.items() if name not in dropped}
    env["PATH"] = f"{stub.parent}{os.pathsep}{env['PATH']}"
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    proc = subprocess.run(
        [sys.executable, "-P", "-c", script],
        cwd=REPO_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=_CHILD_TIMEOUT_SECONDS,
    )
    code, loaded = ast.literal_eval(proc.stdout.strip().splitlines()[-1])
    return code, loaded, marker.exists()


@pytest.mark.live("python")
def test_the_hook_reads_no_settings_and_starts_no_gh_when_no_path_is_deleted(
    tmp_path: Path,
) -> None:
    """Verify a run of the hook for a staged edit loads no settings, no telemetry exporter client
    and no Markdown parser, and starts no `gh` (#10392)."""
    repo, adr_path = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    adr_path.write_text(adr_path.read_text(encoding="utf-8") + "A note.\n", encoding="utf-8")
    _git(repo, "add", "-A")

    assert _run_hook(repo, tmp_path) == (0, [], False)


@pytest.mark.live("python")
def test_a_deletion_that_breaks_no_record_loads_no_adr_reader(tmp_path: Path) -> None:
    """Verify a run of the hook for a deletion that no record names loads no settings, no path
    collector, no Markdown parser, no ADR reader and no `gh` (#10392)."""
    repo, _ = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n", "notes.txt": "n\n"})
    _git(repo, "rm", "-q", "notes.txt")

    assert _run_hook(repo, tmp_path) == (0, [], False)


@pytest.mark.live("python")
def test_a_broken_path_fails_the_hook_with_no_settings_and_no_gh(tmp_path: Path) -> None:
    """Verify a run of the hook still fails a deletion that breaks an accepted record, and reads no
    settings to do it (#10392)."""
    repo, _ = _init_repo(tmp_path, _adr_text(), {"tests/old.py": "x = 1\n"})
    _git(repo, "rm", "-q", "tests/old.py")

    code, loaded, gh_started = _run_hook(repo, tmp_path)

    assert (code, "devops_cli.roadmap.adr" in loaded, gh_started) == (1, True, False)
    assert "devops_cli.config.settings" not in loaded


def test_the_docs_package_still_gives_its_generator_names() -> None:
    """Verify `devops_cli.docs` resolves each name of its `__all__` from the generator on first use."""
    docs = importlib.import_module("devops_cli.docs")
    generator = importlib.import_module("devops_cli.docs.generator")
    assert [getattr(docs, name) for name in docs.__all__] == [
        getattr(generator, name) for name in docs.__all__
    ]


def test_the_docs_package_refuses_an_unknown_name() -> None:
    """Verify an unknown attribute of `devops_cli.docs` raises `AttributeError`."""
    docs = importlib.import_module("devops_cli.docs")
    with pytest.raises(AttributeError, match="no_such_name"):
        _ = docs.no_such_name


def test_multiple_adrs_read_in_one_batch_git_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify reading many ADRs uses one `git cat-file --batch` per revision, not N `git show`
    calls (#9400)."""
    import devops_cli.docs.adr_path_history as module

    repo, _ = _init_repo(
        tmp_path,
        _adr_text(path_line="Uses `tests/old.py`."),
        {
            "tests/old.py": "x = 1\n",
            "tests/keep.py": "y = 2\n",
            "docs/adr/0098-second-record.md": _adr_text(path_line="Uses `tests/keep.py`."),
            "docs/adr/0097-third-record.md": _adr_text(
                status="proposed", path_line="Uses `tests/old.py`."
            ),
        },
    )
    _git(repo, "mv", "tests/old.py", "tests/new.py")

    git_subcommands: list[tuple[str, ...]] = []
    real_run = module.run_subprocess

    def recording_run(cmd: list[str], *args: object, **kwargs: object) -> object:
        if cmd and cmd[0] == "git":
            git_subcommands.append(tuple(cmd[3:5]))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(module, "run_subprocess", recording_run)

    code, output = _run_check(repo, monkeypatch, capsys)

    assert code == 1
    assert "0099-sample-record.md" in output
    assert "0098-second-record.md" not in output
    assert "0097-third-record.md" not in output
    assert not any(sub[0] == "show" for sub in git_subcommands)
    batch_calls = [sub for sub in git_subcommands if sub == ("cat-file", "--batch")]
    assert len(batch_calls) == 2


def test_parse_cat_file_batch_handles_missing_and_multibyte_blobs() -> None:
    """Verify `_parse_cat_file_batch` decodes UTF-8 byte lengths and maps missing entries to ''."""
    from devops_cli.docs.adr_path_history import _parse_cat_file_batch

    body = "héllo — world\n".encode()
    raw = (
        f"abc123 blob {len(body)}\n".encode()
        + body
        + b"\n"
        + b"HEAD:docs/adr/0099-missing.md missing\n"
    )
    parsed = _parse_cat_file_batch(
        ["HEAD:docs/adr/0001-a.md", "HEAD:docs/adr/0099-missing.md"],
        raw,
    )
    assert parsed == {
        "HEAD:docs/adr/0001-a.md": "héllo — world\n",
        "HEAD:docs/adr/0099-missing.md": "",
    }


def test_parse_cat_file_batch_handles_truncated_malformed_and_empty(tmp_path: Path) -> None:
    """Verify `_parse_cat_file_batch` and `_read_many_at` handle malformed/empty inputs (#9400)."""
    from devops_cli.docs.adr_path_history import _parse_cat_file_batch, _read_many_at

    assert _read_many_at(tmp_path, []) == {}
    assert _parse_cat_file_batch(["a", "b"], b"") == {"a": "", "b": ""}
    assert _parse_cat_file_batch(["a"], b"no-newline") == {"a": ""}
    assert _parse_cat_file_batch(["a"], b"bad header\n") == {"a": ""}


def test_read_many_at_preserves_offsets_for_crlf_and_non_utf8_blobs(tmp_path: Path) -> None:
    """Verify `_read_many_at` reads raw bytes so CRLF and non-UTF-8 blobs do not shift offsets (#9670)."""
    from devops_cli.docs.adr_path_history import _read_many_at

    repo = tmp_path / "repo"
    (repo / "docs" / "adr").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for key, value in (("user.email", "ci@example.com"), ("user.name", "CI")):
        _git(repo, "config", key, value)
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "config", "core.autocrlf", "false")

    (repo / "docs" / "adr" / "0001-crlf.md").write_bytes(b"line1\r\nline2\r\n")
    (repo / "docs" / "adr" / "0002-nonutf8.md").write_bytes(b"before \xff\xfe after\n")
    (repo / "docs" / "adr" / "0003-after.md").write_bytes(b"tail-marker-ok\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "add crlf and binary blobs")

    parsed = _read_many_at(
        repo,
        [
            "HEAD:docs/adr/0001-crlf.md",
            "HEAD:docs/adr/0002-nonutf8.md",
            "HEAD:docs/adr/0003-after.md",
        ],
    )

    assert parsed == {
        "HEAD:docs/adr/0001-crlf.md": "line1\r\nline2\r\n",
        "HEAD:docs/adr/0002-nonutf8.md": "before \ufffd\ufffd after\n",
        "HEAD:docs/adr/0003-after.md": "tail-marker-ok\n",
    }
