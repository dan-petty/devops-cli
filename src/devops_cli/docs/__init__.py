"""Documentation generation and validation module for devops-cli.

The generator names resolve on first use (PEP 562). The generator imports the whole CLI, and a
small caller, such as the pre-commit hook `adr-path-history`, needs none of it (#9305).
"""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from devops_cli.docs.generator import (
        CommandDoc,
        CommandGroupDoc,
        DocGenerator,
        MCPToolDoc,
        ParamDoc,
        generated_from,
        sync_marker_block,
    )

__all__ = [
    "CommandDoc",
    "CommandGroupDoc",
    "DocGenerator",
    "MCPToolDoc",
    "ParamDoc",
    "generated_from",
    "sync_marker_block",
]


def __getattr__(name: str) -> Any:
    """Give a name of `__all__` from `devops_cli.docs.generator`, which loads on the first call."""
    if name in __all__:
        return getattr(import_module("devops_cli.docs.generator"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
