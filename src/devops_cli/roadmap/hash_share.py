"""The one rule that puts a share of keys in a group by a hash (#5177, #7269, #9695).

The group of a key is a pure function of the key, so each process and each retry of a run gives the
same answer, and a new key draws again.
"""

from __future__ import annotations

import hashlib
from typing import Final

_SPACE: Final[int] = 1 << 32


def in_hash_share(key: str, share: float) -> bool:
    """Whether `key` is in the `share` (0 to 1) of all keys: the low 32 bits of its SHA-256 against
    the share of their space. A share of 0 or less holds no key, and 1 or more holds each key."""
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[-4:], "big") < share * _SPACE


__all__ = ["in_hash_share"]
