"""The two helpers of the stage tests that read a real plan head (#5410): `head_files` reads the
change folder of a plan head, and `place` makes the locator of a finding."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from devops_cli.roadmap.stage.stage_verify import Locator


def place(part: str, section: str, capability: str = "") -> Locator:
    """The place of a finding (#5410): `part` is a value of `PlanPart`, such as `tasks`."""
    from devops_cli.roadmap.stage.stage_verify import Locator, PlanPart

    return Locator(part=PlanPart(part), section=section, capability=capability)


def head_files(folder: Path) -> dict[str, str]:
    """The change folder of a real plan head in `folder`, as the folder of item #1: its files by
    path from the repository root, under `openspec/changes/1-<slug>/`. The slug is the name of the
    folder after its issue number."""
    change = "1-" + folder.name.split("-", 1)[1]
    return {
        f"openspec/changes/{change}/{path.relative_to(folder).as_posix()}": path.read_text(
            encoding="utf-8"
        )
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }
