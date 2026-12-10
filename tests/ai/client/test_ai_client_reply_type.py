"""Verify that each reply model sent to a provider with `output_type=` is a `StructuredReply` (#9278).

A model that derives from a plain `BaseModel` keeps a field with a default out of the `required`
list of its schema, so a model can answer `{}` and validation fills the defaults (#9198).
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import BaseModel

from devops_cli.ai.client.structured import StructuredReply, structured_output_type
from tests.support.paths import REPO_ROOT

# The names whose value is an output type that the caller got from a typed place: the parameter of
# a function bound by `investigate`, or the field of a `DecisionPoint`, which checks it when it is
# built. The scan does not read the annotation, so mypy and the bound keep that type.
_PASS_THROUGH = frozenset({"output_type"})


class _Plain(BaseModel):
    answer: str = ""


class _Reply(StructuredReply):
    answer: str = ""


def test_the_helper_returns_a_structured_reply_class_as_it_is() -> None:
    """Verify the helper gives back the class that it got."""
    assert structured_output_type(_Reply) is _Reply


def test_the_helper_accepts_a_list_of_a_structured_reply_class() -> None:
    """Verify the helper accepts `list[Reply]`, the type of a model that answers a list."""
    assert structured_output_type(list[_Reply]) == list[_Reply]


def test_the_helper_refuses_a_plain_model() -> None:
    """Verify the helper names a model that does not derive from `StructuredReply`."""
    with pytest.raises(TypeError, match=r"_Plain.*StructuredReply"):
        structured_output_type(_Plain)  # type: ignore[type-var]


def test_the_helper_refuses_a_list_of_a_plain_model() -> None:
    """Verify the helper looks at the item of a list type."""
    with pytest.raises(TypeError, match=r"_Plain.*StructuredReply"):
        structured_output_type(list[_Plain])  # type: ignore[type-var]


def _output_type_values(tree: ast.AST) -> Iterator[ast.expr]:
    """The value of each `output_type=` argument in the calls of `tree`."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "output_type":
                    yield keyword.value


def _is_allowed(value: ast.expr) -> bool:
    """Whether `value` is plain text, a pass-through of a typed value or a call of the helper."""
    if isinstance(value, ast.Name):
        return value.id == "str" or value.id in _PASS_THROUGH
    if isinstance(value, ast.Attribute):
        return value.attr == "output_type"
    if isinstance(value, ast.Call):
        return isinstance(value.func, ast.Name) and value.func.id == "structured_output_type"
    return False


def _direct_models(path: Path) -> list[str]:
    """The `file:line` of each `output_type=` argument in `path` that skips the helper."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    relative = path.relative_to(REPO_ROOT)
    return [
        f"{relative}:{value.lineno} output_type={ast.unparse(value)}"
        for value in _output_type_values(tree)
        if not _is_allowed(value)
    ]


def test_no_source_file_sends_a_reply_model_that_skips_the_helper() -> None:
    """Verify each `output_type=` argument in `src` is `str`, a pass-through or the helper call."""
    found = [
        line for path in sorted((REPO_ROOT / "src").rglob("*.py")) for line in _direct_models(path)
    ]
    assert found == []


def test_the_scan_names_a_direct_model_and_its_line(tmp_path: Path) -> None:
    """Verify the scan fails on a direct model name, and on a model that the helper wraps not."""
    source = tmp_path / "sample.py"
    source.write_text(
        "agent(output_type=Reply)\n"
        "agent(output_type=structured_output_type(Reply))\n"
        "agent(output_type=str)\n",
        encoding="utf-8",
    )
    tree = ast.parse(source.read_text(encoding="utf-8"))
    flagged = [value.lineno for value in _output_type_values(tree) if not _is_allowed(value)]
    assert flagged == [1]


def test_each_dynamic_reply_model_gets_the_base() -> None:
    """Verify each `create_model(...)` call in `src` names a base, so its fields are required."""
    missing: list[str] = []
    for path in sorted((REPO_ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and _calls(node, "create_model")):
                continue
            if not any(keyword.arg == "__base__" for keyword in node.keywords):
                missing.append(f"{path.relative_to(REPO_ROOT)}:{node.lineno}")
    assert missing == []


def _calls(node: ast.Call, name: str) -> bool:
    """Whether `node` calls the function `name`."""
    return isinstance(node.func, ast.Name) and node.func.id == name
