"""Unified verdict writer and structural invariant enforcement for review findings."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from devops_cli.ai.review_schema import Finding, SavedFinding
from devops_cli.config.constants import CONST_VERIFIED_BY_HUMAN
from devops_cli.exceptions.validation import ValidationError
from devops_cli.review.fingerprint import is_fingerprint_v2
from devops_cli.review.state import FindingState, assert_finding_state_invariants

# The labels a finding's status is settled under: a person's verdict, a vulnerability scan's
# match and a dry run's placeholder (#1150). `Finding.verified_by` is plain text, so a session
# saved before #1150 under another label still reads.
VerifiedBy = Literal[
    "human",
    "deterministic:vulnerable_dependency",
    "deterministic:dry_run",
]


_VALID_STATUSES: frozenset[str] = frozenset({"VERIFIED", "INVALIDATED", "MITIGATED", "UNVERIFIED"})


def _check_invalidated_invariants(f: Finding | SavedFinding) -> None:
    if f.reportable or f.verified:
        raise AssertionError(
            f"Invariant violation: INVALIDATED finding must be neither reportable nor verified: {f.title}"
        )
    if getattr(f, "mitigated", False):
        raise AssertionError(
            f"Invariant violation: INVALIDATED finding cannot have mitigated=True: {f.title}"
        )


def _check_verified_invariants(f: Finding | SavedFinding) -> None:
    if not f.verified:
        raise AssertionError(
            f"Invariant violation: VERIFIED finding must have verified=True: {f.title}"
        )
    if not getattr(f, "verified_by", None):
        raise AssertionError(
            f"Invariant violation: VERIFIED finding requires non-empty verified_by: {f.title}"
        )


def _check_unverified_invariants(f: Finding | SavedFinding) -> None:
    if f.verified:
        raise AssertionError(
            f"Invariant violation: UNVERIFIED finding must have verified=False: {f.title}"
        )
    if getattr(f, "verified_by", None) is not None:
        raise AssertionError(
            f"Invariant violation: UNVERIFIED finding must have verified_by=None: {f.title}"
        )


def _check_mitigated_invariants(f: Finding | SavedFinding) -> None:
    if not f.reportable:
        raise AssertionError(
            f"Invariant violation: MITIGATED finding must stay reportable: {f.title}"
        )


_INVARIANT_CHECKERS = {
    "INVALIDATED": _check_invalidated_invariants,
    "VERIFIED": _check_verified_invariants,
    "UNVERIFIED": _check_unverified_invariants,
    "MITIGATED": _check_mitigated_invariants,
}


def assert_verdict_invariants(findings: Sequence[Finding | SavedFinding]) -> None:
    """Enforce verdict invariants across findings.

    Invariants:
    1. INVALIDATED is neither reportable nor verified.
    2. VERIFIED requires verified_by.
    3. UNVERIFIED has neither verified nor verified_by.
    4. MITIGATED stays reportable.
    """
    for f in findings:
        status = getattr(f, "status", None)
        if isinstance(status, str):
            checker = _INVARIANT_CHECKERS.get(status.upper().strip())
            if checker is not None:
                checker(f)


def _build_verdict_updates(
    status: str,
    by: str | None,
    reason: str | None,
    now_iso: str,
    citation_line: int | None,
    mitigating_mechanism: str | None,
) -> dict[str, Any]:
    """Compute structural update dictionary for the given status."""
    if status == "INVALIDATED":
        return {
            "status": "INVALIDATED",
            "verified": False,
            "reportable": False,
            "mitigated": False,
            "verified_by": by,
            "verified_at": now_iso,
            "invalidation_reason": reason,
            "citation_line": citation_line,
            "mitigating_mechanism": mitigating_mechanism,
        }
    if status == "VERIFIED":
        if not by or not str(by).strip():
            raise ValidationError("VERIFIED status requires a non-empty verified_by adjudicator")
        return {
            "status": "VERIFIED",
            "verified": True,
            "reportable": True,
            "mitigated": False,
            "verified_by": by,
            "verified_at": now_iso,
            "invalidation_reason": None,
            "citation_line": citation_line,
        }
    if status == "UNVERIFIED":
        return {
            "status": "UNVERIFIED",
            "verified": False,
            "reportable": True,
            "mitigated": False,
            "verified_by": None,
            "verified_at": None,
            "invalidation_reason": reason,
            "citation_line": citation_line,
        }
    # MITIGATED: reported beside the defect it limits, which is not a verified one (#845).
    return {
        "status": "MITIGATED",
        "verified": False,
        "reportable": True,
        "mitigated": True,
        "verified_by": by,
        "verified_at": now_iso,
        "invalidation_reason": reason,
        "citation_line": citation_line,
        "mitigating_mechanism": mitigating_mechanism,
    }


def _resolve_finding_state_updates(
    finding: Any, norm_status: str, by: str | None
) -> dict[str, Any]:
    """Determine lifecycle state and confirmed_by updates for an adjudicated finding."""
    fp = getattr(finding, "fingerprint_v2", None) or getattr(finding, "fingerprint", None)
    has_fp_v2 = bool(fp and is_fingerprint_v2(str(fp)))
    if norm_status in ("VERIFIED", "MITIGATED") and by == CONST_VERIFIED_BY_HUMAN and has_fp_v2:
        return {"state": FindingState.CONFIRMED, "confirmed_by": "human"}
    if norm_status in ("UNVERIFIED", "INVALIDATED") and (
        hasattr(finding, "state") or hasattr(finding, "confirmed_by")
    ):
        return {"state": FindingState.OPEN, "confirmed_by": None}
    return {}


def apply_verdict[T: (Finding, SavedFinding)](
    finding: T,
    status: str,
    by: str | None,
    reason: str | None = None,
    *,
    citation_line: int | None = None,
    mitigating_mechanism: str | None = None,
    confidence_score: float | None = None,
    verified_at: str | None = None,
    **extra_updates: Any,
) -> T:
    """Apply a unified adjudication verdict to a finding, maintaining core invariants."""
    norm_status = status.upper().strip()
    if norm_status not in _VALID_STATUSES:
        raise ValidationError(
            f"Invalid finding status: {status!r}. Must be one of {_VALID_STATUSES}"
        )

    now_iso = verified_at or datetime.now(UTC).isoformat()
    updates = _build_verdict_updates(
        status=norm_status,
        by=by,
        reason=reason,
        now_iso=now_iso,
        citation_line=citation_line,
        mitigating_mechanism=mitigating_mechanism,
    )

    if confidence_score is not None:
        # Clamped here, where every verdict is written: a parsed finding's validator clamps,
        # but an update does not, and criteria that passed twice once stored 2.0.
        updates["confidence_score"] = min(1.0, max(0.0, confidence_score))

    updates.update(_resolve_finding_state_updates(finding, norm_status, by))

    for key, val in extra_updates.items():
        if val is not None:
            updates[key] = val

    for key, val in updates.items():
        if hasattr(finding, key):
            setattr(finding, key, val)

    assert_verdict_invariants([finding])
    if hasattr(finding, "state"):
        assert_finding_state_invariants([finding])
    return finding
