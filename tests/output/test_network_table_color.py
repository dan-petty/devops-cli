"""Tests for network reference table color formatting."""

import pytest

from devops_cli.models.vulnerability import NetworkReference, SecurityStatus
from devops_cli.output.formatters.tables import format_network_references_table

STATUS_CELLS = [
    ("✓ Safe / Low Risk", "[green]✓ Safe / Low Risk[/green]", None),
    ("LOW CONFIDENCE RISK", "[green]LOW CONFIDENCE RISK[/green]", None),
    ("✓ Safe (Local)", "[green]✓ Safe (Local)[/green]", None),
    ("✓ Safe (Ports: 80)", "[green]✓ Safe (Ports: 80)[/green]", None),
    ("✓ Safe (Documented Example)", "[green]✓ Safe (Documented Example)[/green]", None),
    ("✓ Safe", "[green]✓ Safe[/green]", None),
    ("Unchecked", "[yellow]Unchecked[/yellow]", None),
    ("Flagged (known botnet)", "[red]Flagged (known botnet)[/red]", SecurityStatus.FLAGGED),
    ("! Flagged Low Risk", "[red]! Flagged Low Risk[/red]", SecurityStatus.FLAGGED),
    ("High Risk", "[red]High Risk[/red]", None),
    ("MALICIOUS host", "[red]MALICIOUS host[/red]", None),
]


@pytest.mark.parametrize(
    ("status", "expected_cell", "status_kind"),
    STATUS_CELLS,
    ids=[case[0] for case in STATUS_CELLS],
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
