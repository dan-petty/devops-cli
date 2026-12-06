"""Tests for the ADR code-span path Status History check (`adr-path-history`, #8473)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from devops_cli.docs.adr_path_history import main as adr_path_history_main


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
