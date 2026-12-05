"""Deterministic engine share selection for stage jobs (#7269)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.stage.stage_engine import StageEngine, select_stage_engine


def test_default_coder_with_zero_share_always_returns_coder() -> None:
    """With `engine='coder'` and `engine_share=0`, every item resolves to `coder`."""
    for item in range(1, 25):
        assert (
            select_stage_engine(item, f"devops-cli-stage-{item}", engine="coder", engine_share=0)
            is StageEngine.CODER
        )


def test_explicit_kilo_engine_returns_kilo_even_with_zero_share() -> None:
    """Setting `engine='kilo'` selects Kilo regardless of `engine_share`."""
    assert (
        select_stage_engine(42, "devops-cli-stage-42", engine="kilo", engine_share=0)
        is StageEngine.KILO
    )


def test_full_share_returns_kilo_for_all_items() -> None:
    """With `engine_share=100`, every item resolves to `kilo`."""
    for item in range(1, 25):
        assert (
            select_stage_engine(item, f"devops-cli-stage-{item}", engine="coder", engine_share=100)
            is StageEngine.KILO
        )


@pytest.mark.parametrize("share", [20, 50, 75])
def test_same_item_and_job_returns_same_engine_across_calls(share: int) -> None:
    """Calling the selector twice with the same item, job name, and share is stable."""
    first = select_stage_engine(
        42, "devops-cli-stage-roadmap-42-abcd", engine="coder", engine_share=share
    )
    second = select_stage_engine(
        42, "devops-cli-stage-roadmap-42-abcd", engine="coder", engine_share=share
    )
    assert first is second


def test_partial_share_splits_items_near_target_fraction() -> None:
    """A 50% share selects both engines across 100 attempts near half each."""
    selected = [
        select_stage_engine(item, f"devops-cli-stage-{item}", engine="coder", engine_share=50)
        for item in range(1, 101)
    ]
    kilo_count = sum(1 for engine in selected if engine is StageEngine.KILO)
    assert 30 <= kilo_count <= 70
