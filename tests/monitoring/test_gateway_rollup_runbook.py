"""Runbook text verification for the daily gateway failure rollup (#8624)."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNBOOK_PATH = REPO_ROOT / "docs" / "runbooks" / "gateway-rollup.md"


def test_gateway_rollup_runbook_names_schedule_and_store() -> None:
    """`docs/runbooks/gateway-rollup.md` records the schedule and store path lines."""
    assert RUNBOOK_PATH.is_file(), f"Missing runbook: {RUNBOOK_PATH}"
    lines = {line.strip() for line in RUNBOOK_PATH.read_text(encoding="utf-8").splitlines()}
    assert "schedule=15 1 * * *" in lines
    assert "store=s3://reports-private/gateway-failures/" in lines
