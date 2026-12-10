"""The prompts of the Coder agents tell it to make a folder before it writes a file in it (#9213).

The harness `write_file` makes no parent folder: it fails with "Create the parent directory
first." In 7 days to 2026-12-09, 19% of the `write_file` calls of the stage row failed that way,
and each failure cost one retry turn and one shell turn. The `Coder` has `shell` for the folder,
so the prompt is the fix.
"""

from __future__ import annotations

import pytest

from devops_cli.ai.task_loader import load_task_prompt


@pytest.mark.parametrize("prompt", ["roadmap_stage_coder.md", "roadmap_implement.md"])
def test_the_prompt_tells_the_agent_to_make_a_new_folder_with_mkdir_before_a_write(
    prompt: str,
) -> None:
    text = load_task_prompt(prompt)
    lowered = text.lower()

    assert "`mkdir -p`" in text
    assert "before you write a file in a new folder" in lowered


def test_the_stage_prompt_names_the_capability_folders_of_the_spec_files() -> None:
    text = load_task_prompt("roadmap_stage_coder.md")

    assert "`specs/`" in text
    assert "one shell call" in text.lower()
