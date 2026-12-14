"""Google-28d burn-rate window definitions shared by service dashboards (#7504)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

# Minimum events in the long window for service-dashboard low-sample checks.
SLO_MIN_EVENTS: Final = 20
_SLO_SEVERITY: Final[dict[str, str]] = {"Page": "critical", "Ticket": "warning"}


@dataclass(frozen=True)
class SloBurnRateRow:
    """One row of Table 2 of `docs/guidelines/sre.md`: the two windows of one burn-rate alert."""

    kind: str
    long_window: str
    short_window: str
    burn_rate: Decimal

    @property
    def alert_suffix(self) -> str:
        """The end of the alert name of the row: its kind and its long window, as `Page1h`."""
        return f"{self.kind}{self.long_window}"

    @property
    def severity(self) -> str:
        """The `severity` label of the row."""
        return _SLO_SEVERITY[self.kind]


# The four rows of Table 2 of `docs/guidelines/sre.md`, in the order of the table.
SLO_BURN_RATE_ROWS: Final[tuple[SloBurnRateRow, ...]] = (
    SloBurnRateRow("Page", "1h", "5m", Decimal("13.44")),
    SloBurnRateRow("Page", "6h", "30m", Decimal("5.6")),
    SloBurnRateRow("Ticket", "1d", "2h", Decimal("2.8")),
    SloBurnRateRow("Ticket", "3d", "6h", Decimal("0.93")),
)

__all__ = ["SLO_BURN_RATE_ROWS", "SLO_MIN_EVENTS", "SloBurnRateRow"]
