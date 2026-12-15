"""Code identifier detection for hybrid RAG query boosting (#9901)."""

from __future__ import annotations

import re
from typing import Final

# Matches an identifier-shaped token, including dot-separated qualifiers, without capturing a
# trailing sentence dot.
_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*")
_CAMEL_TRANSITION_RE: Final[re.Pattern[str]] = re.compile(r"[a-z][A-Z]")


def find_code_identifier(query: str) -> str | None:
    """Return the first code-identifier token in `query`, or `None` when none is present.

    A token counts as a code identifier when it contains `_`, contains `.` between identifier
    characters, or contains a lowercase-to-uppercase transition (`[a-z][A-Z]`).
    """
    for match in _TOKEN_RE.finditer(query):
        token = match.group(0)
        if "_" in token or "." in token or _CAMEL_TRANSITION_RE.search(token) is not None:
            return token
    return None
