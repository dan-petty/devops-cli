"""Each `devops` command that a message names is a command that the tree takes (#9243)."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from typing import Any

from pydantic import BaseModel

from devops_cli.core.command_resolver import resolve_devops_argv
from devops_cli.docs.markdown_argv_collector import collect_markdown_argv_references
from devops_cli.lang import MESSAGES


def _texts(value: Any, path: str) -> Iterator[tuple[str, str]]:
    """The path and the text of each string that `value` holds, nested catalogs included."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from _texts(getattr(value, name), f"{path}.{name}")
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        for field in dataclasses.fields(value):
            yield from _texts(getattr(value, field.name), f"{path}.{field.name}")
    elif isinstance(value, tuple | list):
        for index, item in enumerate(value):
            yield from _texts(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _texts(item, f"{path}[{key!r}]")


def test_a_message_names_only_commands_that_the_tree_takes() -> None:
    """A person reads a message and runs the command in a code span, so the span must resolve.
    The removed `devops roadmap retitle` stood in three messages after its removal."""
    problems = [
        f"{path}: {finding.describe()}"
        for path, text in _texts(MESSAGES, "MESSAGES")
        for ref in collect_markdown_argv_references(text, path)
        if (finding := resolve_devops_argv(ref.tokens)) is not None
    ]

    assert problems == []
