"""Sensitive-value redaction for `devops tf output` when an agent calls it (#7061)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

REDACTED_SENSITIVE_VALUE: Final[str] = "(sensitive value)"


def redact_sensitive_outputs(payload: Any) -> Any:
    """Replace `value` with `(sensitive value)` on every mapping entry marked `sensitive: true`."""
    if not isinstance(payload, Mapping):
        return payload
    redacted: dict[Any, Any] = {}
    for key, entry in payload.items():
        if isinstance(entry, Mapping) and entry.get("sensitive") is True:
            updated = dict(entry)
            updated["value"] = REDACTED_SENSITIVE_VALUE
            redacted[key] = updated
        else:
            redacted[key] = entry
    return redacted


def is_sensitive_output(payload: Any, name: str | None = None) -> bool:
    """Whether `name` (or any output when `name` is None) is marked `sensitive: true`."""
    if not isinstance(payload, Mapping):
        return False
    if name is not None:
        entry = payload.get(name)
        return isinstance(entry, Mapping) and entry.get("sensitive") is True
    return any(
        isinstance(entry, Mapping) and entry.get("sensitive") is True for entry in payload.values()
    )


def format_redacted_table(payload: Any, *, name: str | None = None) -> str:
    """Render a redacted `tofu output -json` mapping as human-readable lines."""
    redacted = redact_sensitive_outputs(payload)
    if not isinstance(redacted, Mapping):
        return f"{redacted}\n"
    if name is not None and name in redacted:
        entry = redacted[name]
        value = entry["value"] if isinstance(entry, Mapping) and "value" in entry else entry
        return f"{value}\n"
    lines: list[str] = []
    for key, entry in redacted.items():
        if isinstance(entry, Mapping) and "value" in entry:
            lines.append(f"{key} = {entry['value']}")
        else:
            lines.append(f"{key} = {entry}")
    return ("\n".join(lines) + "\n") if lines else ""


__all__ = [
    "REDACTED_SENSITIVE_VALUE",
    "format_redacted_table",
    "is_sensitive_output",
    "redact_sensitive_outputs",
]
