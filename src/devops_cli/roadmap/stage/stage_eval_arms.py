"""The paired analysis of the two arms of the stage eval (#5501).

A stored report holds one row for each case, and each row names its arm: a row with no arm reads
as arm A. A case passes when its first reply passes every gate and every rule of the plan check;
a case with no first reply fails. The analysis pairs the cases that ran in both arms, takes the
majority result of the repeats of a case, and gives the exact two-sided McNemar p and the lift of
arm B in percentage points. The p is the exact binomial test on the discordant pairs
(`scipy.stats.binomtest`), which is the exact McNemar test.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from scipy.stats import binomtest

from devops_cli.exceptions import ValidationError
from devops_cli.lang import MESSAGES

_ARM_A = "A"
_ARM_B = "B"
_PERCENT = 100.0


@dataclass(frozen=True)
class ArmRow:
    """One result row: the case, its arm, and whether its first reply passed."""

    name: str
    arm: str
    passed: bool


@dataclass(frozen=True)
class ArmComparison:
    """The paired result: the cases that ran in both arms by how they ended, the exact McNemar p,
    and the lift of arm B over arm A in percentage points."""

    pairs: int
    both: int
    b_only: int
    a_only: int
    neither: int
    p_value: float
    lift_points: float


def _passed(row: Mapping[str, Any]) -> bool:
    """Whether the first reply of the row passed every gate and every rule of the plan check."""
    first = row.get("first")
    plan_check = row.get("plan_check")
    if first is None or plan_check is None:
        return False
    return not plan_check and not any(first.values())


def rows_of_report(report: Mapping[str, Any]) -> list[ArmRow]:
    """The result rows of a stored report. A row with no arm reads as arm A."""
    return [
        ArmRow(str(row["name"]), str(row.get("arm") or _ARM_A), _passed(row))
        for row in report.get("case_runs", ())
    ]


def read_rows(paths: Sequence[Path]) -> list[ArmRow]:
    """The result rows of the stored reports in `paths`. A file that is no report raises
    `ValidationError` that names it."""
    rows: list[ArmRow] = []
    for path in paths:
        try:
            rows += rows_of_report(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
            raise ValidationError(
                MESSAGES.roadmap.stage_eval_arms_bad_report.format(path=path, reason=exc),
                field="arms",
            ) from exc
    return rows


def _majority(rows: Iterable[ArmRow]) -> dict[str, bool]:
    """The majority result of each case in one arm: a case passes when more than half of its
    repeats pass."""
    results: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        results[row.name].append(row.passed)
    return {name: sum(seen) * 2 > len(seen) for name, seen in results.items()}


def compare_arms(rows: Iterable[ArmRow]) -> ArmComparison:
    """The paired result of the cases that have a row in arm A and a row in arm B."""
    held = list(rows)
    first = _majority(row for row in held if row.arm == _ARM_A)
    second = _majority(row for row in held if row.arm == _ARM_B)
    names = first.keys() & second.keys()
    both = sum(first[name] and second[name] for name in names)
    b_only = sum(second[name] and not first[name] for name in names)
    a_only = sum(first[name] and not second[name] for name in names)
    neither = len(names) - both - b_only - a_only
    discordant = b_only + a_only
    p_value = binomtest(b_only, discordant, 0.5).pvalue if discordant else 1.0
    lift = (b_only - a_only) / len(names) * _PERCENT if names else 0.0
    return ArmComparison(len(names), both, b_only, a_only, neither, p_value, lift)


def render_arms(result: ArmComparison) -> str:
    """The comparison as text: the pairs, the four counts, the exact p and the lift."""
    texts = MESSAGES.roadmap
    return (
        "\n".join(
            [
                texts.stage_eval_arms_title.format(pairs=result.pairs),
                texts.stage_eval_arms_counts.format(
                    both=result.both,
                    b_only=result.b_only,
                    a_only=result.a_only,
                    neither=result.neither,
                ),
                texts.stage_eval_arms_result.format(p=result.p_value, lift=result.lift_points),
            ]
        )
        + "\n"
    )


def arms_json(result: ArmComparison) -> str:
    """The comparison as JSON."""
    return json.dumps(asdict(result), indent=2) + "\n"


__all__ = [
    "ArmComparison",
    "ArmRow",
    "arms_json",
    "compare_arms",
    "read_rows",
    "render_arms",
    "rows_of_report",
]
