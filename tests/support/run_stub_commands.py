"""Register a stub command module on the root app for the cases of a command metric."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def registered_as_stub(module_app: str) -> Iterator[None]:
    """Register the command module `module_app` on the root app as `stub` while the block runs."""
    from devops_cli.main import app

    app.add_typer(module_app, name="stub")
    try:
        yield
    finally:
        app.registered_commands = [c for c in app.registered_commands if c.name != "stub"]
