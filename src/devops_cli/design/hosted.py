"""Packaged stylesheets for hosted service UIs (#5186, docs/DESIGN.md)."""

from __future__ import annotations

from importlib.resources import files
from typing import Final, Literal, get_args

from devops_cli.exceptions.validation import ValidationError

# A plain alias: the help of a Typer option shows its values, and only the name of a `type` alias.
HostedService = Literal["argocd", "gitea"]
type HostedThemeMode = Literal["light", "dark", "auto"]

HOSTED_UIS: Final[tuple[HostedService, ...]] = get_args(HostedService)
_HOSTED_SERVICE_MODES: Final[dict[HostedService, tuple[HostedThemeMode, ...]]] = {
    "argocd": ("light", "dark", "auto"),
    "gitea": ("auto",),
}


def hosted_css(service: HostedService, mode: HostedThemeMode = "auto") -> str:
    """Return the built token-driven CSS bundle for a hosted UI service and theme mode."""
    if service not in HOSTED_UIS:
        raise ValidationError(f"Unsupported hosted UI service: {service!r}")
    if mode not in _HOSTED_SERVICE_MODES[service]:
        raise ValidationError(f"Unsupported hosted UI theme mode: {mode!r}")
    filename = f"{service}.css" if mode == "auto" else f"{service}-{mode}.css"
    return files("devops_cli.design").joinpath("hosted", filename).read_text(encoding="utf-8")
