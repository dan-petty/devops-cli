"""Each pydantic-ai agent of the source has a fixed name, so its run span is `invoke_agent <name>`
and a span query splits the runs of the rows (#9215)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from pydantic_ai.models.test import TestModel

from devops_cli.ai.client.factory import build_agent

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = REPO_ROOT / "src" / "devops_cli"

_INVESTIGATION_MODULE = "roadmap/refine/refine_investigation.py"
_CONFIRM_MODULE = "roadmap/steps/review_confirm.py"
_JUDGE_MODULE = "roadmap/refine/refine_judge.py"
_INVESTIGATION_CALLER = "roadmap/refine/refine.py"
_DIRECT_AGENT_MODULES = (
    "roadmap/stage/stage_agent.py",
    "roadmap/phases/agent.py",
    "roadmap/phases/rebase.py",
)


def _calls(relative: str, name: str) -> list[ast.Call]:
    """The calls of `name` in the module at `relative`, in the order of the source."""
    tree = ast.parse((SRC_ROOT / relative).read_text(encoding="utf-8"))
    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", "")) == name
    ]
    return sorted(found, key=lambda node: (node.lineno, node.col_offset))


def _modules() -> list[str]:
    """The paths of each Python module of `src/devops_cli`, relative to it."""
    return sorted(path.relative_to(SRC_ROOT).as_posix() for path in SRC_ROOT.rglob("*.py"))


def _name_argument(call: ast.Call) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == "name":
            return keyword.value
    return None


def _literal_names(calls: list[ast.Call], module: str) -> list[str | None]:
    """The string value of the `name` argument of each call, or None when it is not a literal."""
    values: list[str | None] = []
    for call in calls:
        argument = _name_argument(call)
        values.append(argument.value if isinstance(argument, ast.Constant) else None)
    assert calls, f"{module} holds no call"
    return values


def test_build_agent_requires_a_name() -> None:
    """A build with no `name` raises, so a new agent cannot land with the generic span name."""
    with pytest.raises(TypeError) as raised:
        build_agent(TestModel(), task="chat")

    assert "name" in str(raised.value)


def test_each_build_agent_call_names_its_agent() -> None:
    """Each `build_agent` call passes a string literal, except the call of `investigate`, which
    passes the `name` that its caller gave."""
    named: dict[str, list[str | None]] = {}
    for module in _modules():
        calls = _calls(module, "build_agent")
        if not calls:
            continue
        if module == _INVESTIGATION_MODULE:
            assert [
                argument.id if isinstance(argument, ast.Name) else argument
                for argument in (_name_argument(call) for call in calls)
            ] == ["name"]
            continue
        named[module] = _literal_names(calls, module)

    assert named == {
        "ai/client/structured.py": ["structured"],
        "ai/jev.py": ["jev_route"],
        "ai/jev_ask.py": ["jev_ask"],
        "commands/ai.py": ["chat"],
        "research/judge.py": ["research_judge"],
        "roadmap/attempt_evaluation.py": ["attempt_evaluation"],
        "roadmap/decision_step.py": ["decision"],
        "roadmap/intake/intake_jev.py": ["intake_jev"],
        "roadmap/project_review/narrative.py": ["project_review_narrative"],
        "roadmap/resolve_answer.py": ["resolve_refute"],
    }


def test_each_investigate_call_names_its_agent() -> None:
    """Each `investigate` call passes a string literal name, except the one call of the runs of
    a review with read tools, which passes the literal `name` of its callers."""
    named: dict[str, list[str | None]] = {}
    for module in _modules():
        calls = _calls(module, "investigate")
        if not calls:
            continue
        if module == _CONFIRM_MODULE:
            assert [
                ast.unparse(argument) for argument in map(_name_argument, calls) if argument
            ] == ["name"]
            calls = _calls(module, "_run")
        named[module] = _literal_names(calls, module)

    assert named == {
        "roadmap/alternatives.py": ["alternatives_check"],
        "roadmap/alternatives_phases.py": ["alternatives_check"],
        "roadmap/refine/refine.py": ["refine_investigation"],
        "roadmap/refine/refine_judge.py": ["refine_judge"],
        "roadmap/resolve_answer.py": ["resolve_answer"],
        "roadmap/steps/review_confirm.py": [
            "review_confirm",
            "review_premise",
            "review_search",
            "review_defects",
        ],
        "roadmap/alert_agent.py": ["alert_agent"],
        "roadmap/task_agent.py": ["task_agent"],
    }


def test_each_direct_agent_call_names_its_agent() -> None:
    """The three `Agent(...)` calls that `build_agent` does not make pass a literal name."""
    named = {
        module: _literal_names(_calls(module, "Agent"), module) for module in _DIRECT_AGENT_MODULES
    }

    assert named == {
        "roadmap/stage/stage_agent.py": ["stage_plan"],
        "roadmap/phases/agent.py": ["implement_coder"],
        "roadmap/phases/rebase.py": ["rebase"],
    }


def test_the_refine_judge_and_the_investigation_pass_different_names() -> None:
    """The judge and the investigation share `investigate`, so each keeps a span name of its own."""
    judge = _literal_names(_calls(_JUDGE_MODULE, "investigate"), _JUDGE_MODULE)
    investigation = _literal_names(
        _calls(_INVESTIGATION_CALLER, "investigate"), _INVESTIGATION_CALLER
    )

    assert (judge, investigation) == (["refine_judge"], ["refine_investigation"])
    assert judge != investigation
