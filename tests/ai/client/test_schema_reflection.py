"""Unit tests for tool argument refusal envelopes and field path formatting."""

from __future__ import annotations

from devops_cli.ai.schema_reflection import (
    ArgumentRefusal,
    ArgumentViolation,
    format_field_path,
)


def test_format_field_path_variants() -> None:
    """Verify conversion of location sequences into canonical dot-and-bracket notation."""
    cases = [
        ((), "root"),
        (("name",), "name"),
        (("user", "address", "city"), "user.address.city"),
        (("items", 0, "code"), "items[0].code"),
        ((2, "title"), "[2].title"),
    ]
    results = [format_field_path(loc) for loc, _ in cases]
    expected = [exp for _, exp in cases]
    assert results == expected


def test_argument_refusal_numbers_violations_and_caps_the_list() -> None:
    """A refused call lists five numbered violations, counts the rest and sorts what it takes."""
    violations = [
        ArgumentViolation.of(f"extra_{index}", "HALLUCINATED_PARAM", "one of the allowed")
        for index in range(7)
    ]
    envelope = ArgumentRefusal(
        callee="review_pr", violations=violations, allowed_parameters=["post", "number"]
    ).format_envelope()
    assert (
        "Refused `review_pr` before it ran: 7 argument violation(s)." in envelope,
        "5. Parameter: `extra_4`\n   Kind: HALLUCINATED_PARAM" in envelope,
        "Fix: Remove `extra_4`; it is not a parameter of this call." in envelope,
        "6. Parameter" in envelope,
        "... and 2 more." in envelope,
        "Allowed parameters: `number`, `post`." in envelope,
        envelope.endswith("Re-issue the call with every violation corrected."),
    ) == (True, True, True, False, True, True, True)


def test_argument_fixes_follow_the_kind() -> None:
    """A missing argument is added, and any other kind is fixed by sending the expected value."""
    missing = ArgumentViolation.of("number", "MISSING_PARAM", "integer >= 1")
    mismatch = ArgumentViolation.of("number", "TYPE_MISMATCH", "integer >= 1")
    envelope = ArgumentRefusal(
        callee="gh_rate_limit", violations=[], allowed_parameters=[]
    ).format_envelope()
    assert (missing.fix, mismatch.fix, "Allowed parameters: none." in envelope) == (
        "Add `number` as integer >= 1.",
        "Send `number` as integer >= 1.",
        True,
    )
