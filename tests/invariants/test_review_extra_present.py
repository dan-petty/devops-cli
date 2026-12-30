"""Invariant guard verifying the `lizard` review dependency is present in test environments (#6380)."""

from __future__ import annotations

import importlib.util


def _assert_review_extra_present() -> bool:
    """Assert `lizard` resolves cleanly; instruct `uv sync --all-extras` when missing."""
    assert importlib.util.find_spec("lizard") is not None, (
        "The `lizard` package required by `review_window` tests is missing from this Python "
        "environment; run `uv sync --all-extras` (or install the `dev` dependency group)."
    )
    return True


def test_review_extra_lizard_is_installed() -> None:
    """`lizard` is installed in the test environment so `review_window` contracts replay consistently."""
    assert _assert_review_extra_present()
