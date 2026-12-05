"""Stage agent engine selection between stock `Coder` and `Kilo` CLI (#7269)."""

from __future__ import annotations

import hashlib
from enum import StrEnum

_MAX_PERCENT: int = 100
_UINT32_SPACE: int = 1 << 32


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
    if engine_share <= 0:
        return StageEngine.CODER
    if engine_share >= _MAX_PERCENT:
        return StageEngine.KILO
    key = f"{item}:{job_name or ''}"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[-4:], "big")
    if bucket < (engine_share / _MAX_PERCENT) * _UINT32_SPACE:
        return StageEngine.KILO
    return StageEngine.CODER


__all__ = ["StageEngine", "select_stage_engine"]
