"""Stage agent engine selection between stock `Coder` and `Kilo` CLI (#7269)."""

from __future__ import annotations

from enum import StrEnum

from devops_cli.roadmap.hash_share import in_hash_share

_MAX_PERCENT: int = 100


class StageEngine(StrEnum):
    """Execution harness selected for the stage agent phase."""

    CODER = "coder"
    KILO = "kilo"


def select_stage_engine(
    item: int,
    job_name: str | None = None,
    *,
    engine: str | StageEngine = StageEngine.CODER,
    engine_share: int = 0,
) -> StageEngine:
    """Deterministically select `StageEngine` for `(item, job_name)` given config settings.

    - Explicit `engine="kilo"` always returns `StageEngine.KILO`.
    - `engine_share <= 0` returns `StageEngine.CODER`; `engine_share >= 100` returns `StageEngine.KILO`.
    - Otherwise hashes `f"{item}:{job_name or ''}"` so pod retries for the same Job keep one engine
      while fresh Jobs draw across the configured share.
    """
    normalized = str(engine).strip().casefold()
    if normalized == StageEngine.KILO:
        return StageEngine.KILO
    if in_hash_share(f"{item}:{job_name or ''}", engine_share / _MAX_PERCENT):
        return StageEngine.KILO
    return StageEngine.CODER


__all__ = ["StageEngine", "select_stage_engine"]
