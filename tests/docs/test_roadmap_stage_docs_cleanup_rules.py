"""`docs/roadmap/stage.md` names the item Status of each branch-deletion rule of the cleanup row."""

from __future__ import annotations

from pathlib import Path

STAGE_DOC = Path(__file__).resolve().parents[2] / "docs" / "roadmap" / "stage.md"


def _rule_rows() -> dict[str, str]:
    """The rule of each row of the branch-deletion table, with its item Status."""
    rows: dict[str, str] = {}
    inside = False
    for line in STAGE_DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            if inside:
                break
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not inside:
            if "The rule" in cells and "The item Status" in cells:
                inside = True
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        rows[cells[0]] = cells[1]
    return rows


def _status(name: str) -> str:
    matches = [status for rule, status in _rule_rows().items() if name in rule.lower()]
    assert len(matches) == 1, name
    return matches[0].lower()


def test_the_table_names_the_status_of_each_branch_deletion_rule() -> None:
    rejected = _status("rejected plan")
    closed = _status("closed item")
    app_only = _status("app-only")
    started = _status("closed plan branch of a started item")

    assert ("new" in rejected and "ready" in rejected) is True
    assert closed == "closed"
    assert "not ready" in app_only
    assert ("not new" in started and "not ready" in started) is True
