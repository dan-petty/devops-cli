"""Unit tests for Difftastic structural AST diff provider."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from devops_cli.ai.diff.difftastic import get_structural_diff
from devops_cli.exceptions import SecurityError
from tests.support.github_token_samples import installation_token


def test_get_structural_diff_unified_fallback(tmp_path: Path) -> None:
    file_a = tmp_path / "a.py"
    file_b = tmp_path / "b.py"
    file_a.write_text("def foo():\n    return 1\n")
    file_b.write_text("def foo():\n    return 2\n")

    diff = get_structural_diff(file_a, file_b, repo_root=tmp_path)
    assert "-    return 1" in diff
    assert "+    return 2" in diff


@patch("shutil.which", return_value="/usr/local/bin/difft")
@patch("devops_cli.ai.diff.difftastic.run_subprocess")
def test_get_structural_diff_with_difft(
    mock_run: MagicMock, mock_which: MagicMock, tmp_path: Path
) -> None:
    mock_run.return_value = MagicMock(returncode=0, stdout="structural diff output\n", stderr="")
    file_a = tmp_path / "a.py"
    file_b = tmp_path / "b.py"
    diff = get_structural_diff(file_a, file_b, repo_root=tmp_path)
    assert diff == "structural diff output\n"
    assert mock_run.called


@patch("devops_cli.ai.diff.difftastic.run_subprocess")
def test_get_structural_diff_git_branch(mock_run: MagicMock, tmp_path: Path) -> None:
    mock_run.return_value = MagicMock(returncode=0, stdout="git diff branch output\n", stderr="")
    diff = get_structural_diff("feat/x", branch="feat/x", base="main", repo_root=tmp_path)
    assert diff == "git diff branch output\n"


def test_get_structural_diff_path_containment_violation(tmp_path: Path) -> None:
    safe_file = tmp_path / "safe.py"
    safe_file.write_text("print('hello')\n")
    outside_file = tmp_path.parent / "outside.py"

    with pytest.raises(SecurityError, match="Path traversal detected"):
        get_structural_diff(outside_file, safe_file, repo_root=tmp_path)

    with pytest.raises(SecurityError, match="Path traversal detected"):
        get_structural_diff(safe_file, outside_file, repo_root=tmp_path)


def test_get_structural_diff_empty(tmp_path: Path) -> None:
    diff = get_structural_diff(tmp_path / "a.py", repo_root=tmp_path)
    assert diff == ""


def test_sanitize_diff_output_secrets() -> None:
    from devops_cli.ai.diff.difftastic import sanitize_diff_output

    raw_diff = (
        "--- a/config.py\n"
        "+++ b/config.py\n"
        "+ api_key = 'sk-abcdef1234567890abcdef1234567890'\n"
        "+ token = 'ghp_123456789012345678901234567890123456'\n"
        "+ aws_key = 'AKIA1234567890ABCDEF'\n"
    )
    sanitized = sanitize_diff_output(raw_diff)
    assert "sk-" not in sanitized
    assert "ghp_" not in sanitized
    assert "AKIA" not in sanitized
    assert "<masked-" in sanitized


def test_a_diff_and_a_text_have_one_set_of_masking_rules() -> None:
    """The diff keeps the name of the setting, as each other masked text does."""
    from devops_cli.ai.diff.difftastic import sanitize_diff_output
    from devops_cli.security.sanitizer import mask_secrets

    line = '+ password = "correcthorse"\n+ webhook_secret = "hunter2hunter2"\n'

    assert sanitize_diff_output(line) == mask_secrets(line)
    assert sanitize_diff_output(line) == (
        '+ password=<masked-password>\n+ webhook_secret = "<masked-secret>"\n'
    )


def test_sanitize_diff_output_masks_a_whole_installation_token() -> None:
    """A ``ghs_APPID_JWT`` token is masked whole, its JWT payload and signature included."""
    from devops_cli.ai.diff.difftastic import sanitize_diff_output

    assert (
        sanitize_diff_output(f"+ remote: {installation_token()} rejected\n")
        == "+ remote: <masked-github-token> rejected\n"
    )


def test_get_structural_diff_file_size_limit(tmp_path: Path) -> None:
    from unittest.mock import patch

    file_a = tmp_path / "a.py"
    file_b = tmp_path / "b.py"
    file_a.write_text("a" * 100)
    file_b.write_text("b" * 100)

    with patch("devops_cli.ai.diff.difftastic.CONST_MAX_FILE_SIZE_BYTES", 50):
        diff = get_structural_diff(file_a, file_b, repo_root=tmp_path)
        assert "exceeds maximum allowed size" in diff


def test_diff_memory_ceiling() -> None:
    from devops_cli.ai.diff.difftastic import MAX_DIFF_TEXT_CHARS, sanitize_diff_output

    huge_diff = "+" * (MAX_DIFF_TEXT_CHARS + 100)
    sanitized = sanitize_diff_output(huge_diff)
    assert "truncated" in sanitized.lower()
    assert len(sanitized) < len(huge_diff)
