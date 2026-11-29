"""The prompt of the implement step names the section of the rules and the tools that the code
gives it (#3006, #3097)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.ai.task_loader import load_task_prompt
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore

PROMPT = "roadmap_implement_step.md"


def test_the_prompt_names_the_section_that_holds_the_rules() -> None:
    from devops_cli.roadmap.step_rules import RULES_HEADING

    prompt = load_task_prompt(PROMPT)

    assert f'"{RULES_HEADING}"' in prompt


def test_the_rendered_prompt_names_create_directory_and_holds_no_python_mkdir() -> None:
    from devops_cli.roadmap.implement.implement_step import step_instructions

    rendered = step_instructions()

    assert "create_directory" in rendered
    assert not any(
        "python" in line and "-c" in line and "mkdir" in line for line in rendered.splitlines()
    )


def test_the_tools_table_lists_the_registry_tools() -> None:
    from devops_cli.roadmap.implement.implement_step import step_instructions
    from devops_cli.roadmap.tools import HOLDER_IMPLEMENT, TOOLS, tool_names

    prompt = step_instructions()
    for name in tool_names(HOLDER_IMPLEMENT):
        entry = TOOLS[name]
        access = "read" if entry.read_only else "write"
        assert f"| `{name}` | {access} | {entry.purpose} |" in prompt


def _write_hooks(path: Path, ids: list[str]) -> Path:
    hooks = "\n".join(f"      - id: {hid}" for hid in ids)
    body = "repos:\n  - repo: local\n    hooks:\n" + hooks + "\n" if ids else "repos: []\n"
    path.write_text(body, encoding="utf-8")
    return path


def test_step_instructions_lists_trusted_hook_ids(tmp_path: Path) -> None:
    """#4645: rendered implement prompt lists hook ids from the trusted config."""
    from devops_cli.roadmap.implement.implement_step import step_instructions

    trusted = _write_hooks(tmp_path / "trusted.yaml", ["ruff-check", "ast-grep"])
    rendered = step_instructions(trusted)

    assert "ruff-check" in rendered
    assert "ast-grep" in rendered


def test_step_instructions_with_no_hooks_says_so_and_names_no_tools(tmp_path: Path) -> None:
    """#4645: repository with no hooks states there are no hooks and omits ruff and ast-grep."""
    from devops_cli.roadmap.implement.implement_step import step_instructions
    from devops_cli.roadmap.toolchains import NEUTRAL_PRESET

    empty = _write_hooks(tmp_path / "empty.yaml", [])
    rendered_empty = step_instructions(empty, preset=NEUTRAL_PRESET)
    rendered_none = step_instructions(None, preset=NEUTRAL_PRESET)

    for rendered in (rendered_empty, rendered_none):
        lower = rendered.lower()
        assert "there are no hooks" in lower
        assert "ruff" not in lower
        assert "ast-grep" not in lower


def test_step_instructions_omits_hooks_whose_program_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#4645: hooks in HOOK_PROGRAMS whose binary is absent from PATH are omitted."""
    from devops_cli.roadmap import runner_tools
    from devops_cli.roadmap.implement.implement_step import step_instructions

    monkeypatch.setitem(runner_tools.HOOK_PROGRAMS, "missing-hook", ("definitely-absent-bin",))
    trusted = _write_hooks(tmp_path / "trusted.yaml", ["ruff-check", "missing-hook"])
    rendered = step_instructions(trusted)

    assert "ruff-check" in rendered
    assert "missing-hook" not in rendered


def test_build_step_inputs_reads_hooks_from_base_commit_not_checkout(
    implement_checkout: Path,
    implement_store: InMemoryRoadmapStore,
) -> None:
    """#4645: checkout .pre-commit-config.yaml edits cannot alter the prompt hook sentence."""
    from devops_cli.roadmap.implement.implement_hooks import trusted_config
    from devops_cli.roadmap.implement.implement_step import build_step_inputs
    from tests.support.implement_step import WINDOW, git

    _write_hooks(implement_checkout / ".pre-commit-config.yaml", ["base-hook"])
    git(implement_checkout, "add", ".pre-commit-config.yaml")
    git(implement_checkout, "commit", "-m", "seed base hook")
    base_sha = git(implement_checkout, "rev-parse", "HEAD").strip()

    # Edit checkout hooks without committing; trusted_config must read base_sha only.
    _write_hooks(implement_checkout / ".pre-commit-config.yaml", ["checkout-only-hook"])
    trusted = trusted_config(implement_checkout, base_sha)
    assert trusted is not None

    inputs = build_step_inputs(
        implement_store,
        item=1,
        group=1,
        source=implement_checkout,
        window=WINDOW,
        hooks=trusted,
    )

    assert "base-hook" in inputs.instructions
    assert "checkout-only-hook" not in inputs.instructions
