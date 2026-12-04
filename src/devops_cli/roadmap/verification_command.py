"""How a reason about a verification command shows the command (#3262, #3263).

The implement step runs a verification command as a list of words, never through a shell. A reason
that names a word or a command shows it through `shown`.
"""

from __future__ import annotations

_SHOWN_CHARS = 60


def shown(text: str, limit: int = _SHOWN_CHARS) -> str:
    """`text` for a reason or a problem: control characters (a line break, a NUL byte, ESC) and
    characters outside ASCII (a bidi override, NEL) are escaped, and a long text is cut with `...`.
    A reason never holds a raw control character. Every word and every command that a reason
    names goes through this function."""
    escaped = text.encode("unicode_escape").decode("ascii")
    return escaped if len(escaped) <= limit else f"{escaped[:limit]}..."
