"""The waiting functions and the monotonic clock reading the libraries take (#1320)."""

from __future__ import annotations

import sys
import time


def sleep(seconds: float) -> None:
    # Clock seam is the one allowed real wait in the codebase (#4669).
    time.sleep(seconds)  # noqa: TID251


async def sleep_async(seconds: float) -> None:
    """Sleep for `seconds` through the async clock seam."""
    sys.audit("devops_cli.clock.sleep_async", float(seconds))
    import anyio

    await anyio.sleep(seconds)


def monotonic() -> float:
    return time.monotonic()


__all__ = ["monotonic", "sleep", "sleep_async"]
