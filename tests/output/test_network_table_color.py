"""Tests for network reference table color formatting."""

import pytest

from devops_cli.models.vulnerability import NetworkReference, SecurityStatus
from devops_cli.output.formatters.tables import format_network_references_table

STATUS_CELLS = [
    ("✓ Safe / Low Risk", "[status.ok]✓ Safe / Low Risk[/status.ok]", None),
    ("LOW CONFIDENCE RISK", "[status.ok]LOW CONFIDENCE RISK[/status.ok]", None),
    ("✓ Safe (Local)", "[status.ok]✓ Safe (Local)[/status.ok]", None),
    ("✓ Safe (Ports: 80)", "[status.ok]✓ Safe (Ports: 80)[/status.ok]", None),
    ("✓ Safe (Documented Example)", "[status.ok]✓ Safe (Documented Example)[/status.ok]", None),
    ("✓ Safe", "[status.ok]✓ Safe[/status.ok]", None),
    ("Unchecked", "[status.warn]Unchecked[/status.warn]", None),
    (
        "Flagged (known botnet)",
        "[status.error]Flagged (known botnet)[/status.error]",
        SecurityStatus.FLAGGED,
    ),
    (
        "! Flagged Low Risk",
        "[status.error]! Flagged Low Risk[/status.error]",
        SecurityStatus.FLAGGED,
    ),
    ("High Risk", "[status.error]High Risk[/status.error]", None),
    ("MALICIOUS host", "[status.error]MALICIOUS host[/status.error]", None),
]


STATUS_CELL_IDS = [case[0].replace("✓", "ok") for case in STATUS_CELLS]


@pytest.mark.parametrize(
    ("status", "expected_cell", "status_kind"),
    STATUS_CELLS,
    ids=STATUS_CELL_IDS,
)
def test_the_network_table_colors_a_status_by_its_risk(
    status: str, expected_cell: str, status_kind: SecurityStatus | None
) -> None:
    """A status cell is green when safe, yellow when unchecked and red when flagged."""
    reference = NetworkReference(
        target="https://valid-target.com",
        reference_type="url",
        source_file="src/test.py",
        line_number=1,
        security_status=status,
        status_kind=status_kind,
    )

    table = format_network_references_table([reference])

    assert len(table.rows) == 1, f"No row returned for status '{status}'"
    assert table.rows[0][3] == expected_cell


def test_network_table_color_param_ids_stay_ascii_across_sessions() -> None:
    """Explicit parametrize id lists stay ASCII so repeated in-process pytest.main runs match."""
    assert all(case_id.isascii() for case_id in STATUS_CELL_IDS)
