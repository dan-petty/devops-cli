"""Tests for toolchain presets and their runner tool requirements (#4648)."""

from __future__ import annotations

from collections.abc import Sequence

from devops_cli.roadmap.project_profile import resolve_profile
from devops_cli.roadmap.runner_tools import NOT_IN_RUNNER, tool_names
from devops_cli.roadmap.toolchains import PRESETS, ToolchainPreset
from tests.support.roadmap_stage import StageRepo


def _command_program(argv: Sequence[str]) -> str:
    """Return the invoked program of a preset command, unwrapping a leading `uv run`."""
    words = list(argv)
    if words[:2] == ["uv", "run"]:
        return words[2]
    return words[0]


def _preset_commands(preset: ToolchainPreset) -> list[tuple[str, ...]]:
    """Return every command tuple configured on `preset`."""
    candidates = (
        preset.static_check,
        preset.test_command,
        preset.docs_verification,
        preset.snapshot_update,
        preset.archive_argv,
    )
    return [tuple(cmd) for cmd in candidates if cmd]


def test_python_preset_resolves_and_enables_test_selection(stage_repo: StageRepo) -> None:
    """`python` preset names `ruff` static check, `pytest {tests}`, and `test_selection=True`."""
    preset = PRESETS["python"]
    stage_repo.track({".devops/roadmap.toml": '[project]\ntoolchain = "python"\n'})
    resolved = resolve_profile(stage_repo.clone, "origin/main")

    assert (
        preset.name,
        preset.static_check[0] if preset.static_check else None,
        preset.test_command is not None and preset.test_command[0] == "pytest",
        preset.test_command is not None and "{tests}" in preset.test_command,
        preset.test_selection,
        resolved.preset == preset,
    ) == ("python", "ruff", True, True, True, True)


def test_shell_preset_resolves_with_shellcheck_and_no_tests(stage_repo: StageRepo) -> None:
    """`shell` preset names `shellcheck` static check, no test command, and `test_selection=False`."""
    preset = PRESETS["shell"]
    stage_repo.track({".devops/roadmap.toml": '[project]\ntoolchain = "shell"\n'})
    resolved = resolve_profile(stage_repo.clone, "origin/main")

    assert (
        preset.name,
        preset.static_check[0] if preset.static_check else None,
        preset.test_command,
        preset.test_selection,
        resolved.preset == preset,
    ) == ("shell", "shellcheck", None, False, True)


def test_every_preset_command_program_is_in_runner_tools() -> None:
    """Every program named by any preset command must be in `RUNNER_TOOLS` and not `NOT_IN_RUNNER`."""
    held = set(tool_names())
    missing: list[str] = []
    banned: list[str] = []

    for preset_name, preset in sorted(PRESETS.items()):
        for argv in _preset_commands(preset):
            program = _command_program(argv)
            if program not in held:
                missing.append(f"{preset_name}: {program}")
            if program in NOT_IN_RUNNER:
                banned.append(f"{preset_name}: {program}")

    assert (missing, banned) == ([], [])
