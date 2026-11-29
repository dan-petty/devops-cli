"""Verify the `devops roadmap` command module split and group help (#3186)."""

from __future__ import annotations

import ast

from typer.testing import CliRunner

from devops_cli.commands import roadmap, roadmap_items, roadmap_jobs, roadmap_shared
from devops_cli.lang import HELP
from tests.support.paths import REPO_ROOT

_JOB_COMMANDS = frozenset(
    {
        "intake",
        "refine",
        "alternatives",
        "retitle",
        "resolve",
        "consolidate",
        "stage",
        "run",
        "implement",
        "repair",
        "finding-issues",
        "pause",
        "resume",
    }
)
_ITEM_COMMANDS = frozenset(
    {
        "plan-check",
        "plan-recheck",
        "explain",
        "follow",
        "inbox",
        "intake-timing",
        "registries",
        "return",
        "claim",
        "release",
    }
)
_SHARED_HELPERS = ("_open_store", "_target", "_exit_on_failure", "_one_mode", "_refuse")


def _imported_from_shared(path: str) -> set[str]:
    tree = ast.parse((REPO_ROOT / path).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "devops_cli.commands.roadmap_shared":
            imported.update(alias.name for alias in node.names)
    return imported


def test_roadmap_app_registers_all_commands_and_subapps() -> None:
    """The roadmap app registers all job commands, item commands, and sub-apps."""
    cmd_names = {cmd.name for cmd in roadmap.app.registered_commands}
    group_names = {group.name for group in roadmap.app.registered_groups}

    assert (cmd_names, group_names) == (_JOB_COMMANDS | _ITEM_COMMANDS, {"eval", "review", "step"})


def test_job_and_item_callbacks_live_in_dedicated_modules() -> None:
    """Every job callback belongs to roadmap_jobs and every item callback to roadmap_items."""
    modules = {
        cmd.name: cmd.callback.__module__
        for cmd in roadmap.app.registered_commands
        if cmd.name is not None and cmd.callback is not None
    }

    assert {name: modules[name] for name in _JOB_COMMANDS} == dict.fromkeys(
        _JOB_COMMANDS, roadmap_jobs.__name__
    )
    assert {name: modules[name] for name in _ITEM_COMMANDS} == dict.fromkeys(
        _ITEM_COMMANDS, roadmap_items.__name__
    )


def test_shared_helpers_are_defined_in_roadmap_shared_and_imported() -> None:
    """The shared helpers live in roadmap_shared and are imported by roadmap_jobs and roadmap_items."""
    helper_modules = {name: getattr(roadmap_shared, name).__module__ for name in _SHARED_HELPERS}
    jobs_imports = _imported_from_shared("src/devops_cli/commands/roadmap_jobs.py")
    items_imports = _imported_from_shared("src/devops_cli/commands/roadmap_items.py")

    assert (
        helper_modules,
        all(name in jobs_imports for name in _SHARED_HELPERS),
        all(name in items_imports for name in _SHARED_HELPERS),
    ) == (dict.fromkeys(_SHARED_HELPERS, roadmap_shared.__name__), True, True)


def test_roadmap_group_help_names_pipeline() -> None:
    """HELP.roadmap.app and `devops roadmap --help` name the plan and implement pipeline."""
    result = CliRunner().invoke(roadmap.app, ["--help"])

    assert (
        result.exit_code,
        "plan and implement pipeline" in HELP.roadmap.app,
        "plan and implement pipeline" in result.stdout,
    ) == (0, True, True)
