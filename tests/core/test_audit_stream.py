"""Tests for the destination of the audit log."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.core.audit import _resolve_audit_log_dest
from devops_cli.exceptions import SecurityError


def test_resolve_audit_log_dest_security_check(
    monkeypatch: pytest.MonkeyPatch, isolate_data_dir: Path
) -> None:
    """_resolve_audit_log_dest accepts a path in the data directory of the settings and rejects
    one outside it."""
    allowed_file = isolate_data_dir / "audit_test.jsonl"
    monkeypatch.setenv("DEVOPS_CLI_AUDIT_LOG_DEST", str(allowed_file))
    assert _resolve_audit_log_dest(None) == allowed_file.resolve()

    # Outside path should raise SecurityError
    monkeypatch.setenv("DEVOPS_CLI_AUDIT_LOG_DEST", "/etc/passwd")
    with pytest.raises(SecurityError, match="must be within"):
        _resolve_audit_log_dest(None)


def test_resolve_audit_log_dest_default_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify _resolve_audit_log_dest resolves a relative path of the settings."""
    from unittest.mock import MagicMock, patch

    monkeypatch.delenv("DEVOPS_CLI_AUDIT_LOG_DEST", raising=False)

    mock_settings = MagicMock()
    mock_settings.data.audit_log_path = Path(".data/audit.jsonl")

    with (
        patch("devops_cli.config.settings.load_settings", return_value=mock_settings),
        patch("devops_cli.core.repo.main_worktree_root", return_value=tmp_path),
    ):
        resolved = _resolve_audit_log_dest(None)
        assert resolved == (tmp_path / ".data" / "audit.jsonl").resolve()
