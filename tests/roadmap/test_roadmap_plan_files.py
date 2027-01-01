"""The one plan-path rule, shared by the stage `publish` and the `publish` of a fix round of a plan
draft (#12415)."""

from __future__ import annotations

from pathlib import Path

from devops_cli.lang import MESSAGES
from devops_cli.roadmap.plan_files import plan_change_folder, plan_path_refused

FOLDER = "openspec/changes/12415-keep-the-fix-round-of-a"


def test_the_plan_path_rule_names_its_refused_path(tmp_path: Path) -> None:
    path = "src/devops_cli/roadmap/phases/publish.py"
    assert plan_path_refused(path, FOLDER) == MESSAGES.roadmap.stage_publish_path_refused.format(
        path=path, folder=FOLDER
    )
    plan_files = (
        ".openspec.yaml",
        "proposal.md",
        "design.md",
        "tasks.md",
        "specs/roadmap-fix-checks/spec.md",
    )
    for name in plan_files:
        assert plan_path_refused(f"{FOLDER}/{name}", FOLDER) == ""
        assert plan_path_refused(f"{FOLDER}/{name}", "") != ""

    (tmp_path / FOLDER).mkdir(parents=True)
    (tmp_path / FOLDER / "proposal.md").write_text("# Proposal\n", encoding="utf-8")
    assert plan_change_folder(tmp_path, 12415) == FOLDER
    assert plan_change_folder(tmp_path, 99999) == ""
