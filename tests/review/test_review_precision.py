"""Offline precision and Wilson interval reporting for review findings (#5522)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from devops_cli.ai.review.history import review_subject
from devops_cli.ai.review_schema import SavedFinding
from devops_cli.commands.review import app as review_app

runner = CliRunner()


def _verdicts(
    *, verified: int = 0, mitigated: int = 0, invalidated: int = 0, unverified: int = 0
) -> list[str]:
    return (
        ["VERIFIED"] * verified
        + ["MITIGATED"] * mitigated
        + ["INVALIDATED"] * invalidated
        + ["UNVERIFIED"] * unverified
    )


def test_mitigated_and_unverified_verdicts() -> None:
    """Verified and mitigated findings count as true positives; unverified stay out of n (#5522)."""
    from devops_cli.review.precision import review_precision

    result = review_precision(_verdicts(verified=4, mitigated=2, invalidated=2, unverified=2))

    assert result.interval is not None
    assert (
        result.n,
        result.precision,
        result.unverified,
        round(result.interval[0], 3),
        round(result.interval[1], 3),
    ) == (8, pytest.approx(0.75), 2, 0.409, 0.929)


def test_fixed_verdicts_give_wilson_interval() -> None:
    """Eight verified and two invalidated findings yield precision 0.8 and CI 0.490..0.943."""
    from devops_cli.review.precision import review_precision

    result = review_precision(_verdicts(verified=8, invalidated=2))

    assert result.interval is not None
    assert (
        result.n,
        result.precision,
        round(result.interval[0], 3),
        round(result.interval[1], 3),
    ) == (10, pytest.approx(0.8), 0.490, 0.943)


def test_no_decided_verdicts_returns_none() -> None:
    """When only unverified findings exist, precision and interval are None (#5522)."""
    from devops_cli.review.precision import review_precision

    result = review_precision(_verdicts(unverified=5))

    assert (result.n, result.precision, result.interval, result.unverified) == (0, None, None, 5)


def test_statsmodels_proportion_confint_is_called_with_wilson_and_alpha_005(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`review_precision` delegates to `proportion_confint(..., method='wilson', alpha=0.05)`."""
    import devops_cli.review.precision as precision_module

    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def spy_confint(*args: Any, **kwargs: Any) -> tuple[float, float]:
        calls.append((args, kwargs))
        return (0.490, 0.943)

    monkeypatch.setattr(precision_module, "proportion_confint", spy_confint)
    precision_module.review_precision(_verdicts(verified=8, invalidated=2))

    assert calls == [((8, 10), {"method": "wilson", "alpha": 0.05})]


def test_review_stats_prints_precision_line(
    tmp_path: Path, write_review_session: Callable[..., Path]
) -> None:
    """`devops review stats` appends one `review_precision` summary line (#5522)."""
    findings = [
        SavedFinding(
            persona="architect",
            severity="MEDIUM",
            title=f"Valid {i}",
            location=f"a.py:{i}",
            status="VERIFIED",
        )
        for i in range(1, 25)
    ] + [
        SavedFinding(
            persona="architect",
            severity="MEDIUM",
            title=f"FP {i}",
            location=f"b.py:{i}",
            status="INVALIDATED",
        )
        for i in range(1, 7)
    ]
    write_review_session(
        tmp_path / "20261128-120000",
        generated_at="2026-11-28T12:00:00+00:00",
        subject=review_subject("diff", "HEAD", ["a.py"]),
        findings=findings,
    )

    result = runner.invoke(review_app, ["stats", "--reviews-dir", str(tmp_path)])

    assert (
        result.exit_code,
        "review_precision n=30 precision=0.800 ci_low=0.627 ci_high=0.905"
        in " ".join(result.output.split()),
    ) == (0, True)


def test_review_stats_prints_none_precision_when_no_finding_is_decided(
    tmp_path: Path, write_review_session: Callable[..., Path]
) -> None:
    """When saved findings are all UNVERIFIED, `devops review stats` prints `none` fields."""
    findings = [
        SavedFinding(
            persona="architect",
            severity="MEDIUM",
            title=f"Pending {i}",
            location=f"a.py:{i}",
            status="UNVERIFIED",
        )
        for i in range(1, 4)
    ]
    write_review_session(
        tmp_path / "20261128-120000",
        generated_at="2026-11-28T12:00:00+00:00",
        subject=review_subject("diff", "HEAD", ["a.py"]),
        findings=findings,
    )

    result = runner.invoke(review_app, ["stats", "--reviews-dir", str(tmp_path)])

    assert (
        result.exit_code,
        "review_precision n=0 precision=none ci_low=none ci_high=none"
        in " ".join(result.output.split()),
    ) == (0, True)
