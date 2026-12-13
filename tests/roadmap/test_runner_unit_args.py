"""Each container of a runner Job on the phases accepts the args of its unit (#9270).

`build_job` adds `--phase <phase> --work /run/roadmap` to the args of each container of CronJob
`devops-cli-runner` (#3700). A command that does not take the two options exits 2 in `prepare`,
and the Job fails before `agent` starts. The test builds the Job of each unit of a row from the
phased CronJob and parses the args of each container as the CLI does. The implement unit has its
test in `tests/roadmap/implement/test_roadmap_implement_submit.py`, because only a round makes
it. The units of infra-plan and infra-apply are here too (#9286).
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.roadmap.fix_checks_row import FixConflictDue, FixDue, fix_conflict_unit, fix_unit
from devops_cli.roadmap.job_launcher import RunnerUnit, runner_job
from devops_cli.roadmap.steps.docs_audit import docs_audit_unit
from devops_cli.roadmap.steps.infra_apply import infra_apply_unit
from devops_cli.roadmap.steps.infra_plan import infra_plan_unit
from tests.support.job_templates import parsed_phases, phase_cronjob_template

REPO = "example/project"
HEAD = "a" * 40
NOW = datetime(2026, 12, 10, tzinfo=UTC)
PHASES = {"prepare": "prepare", "agent": "agent", "publish": "publish"}


def _unit(row: str, *, confirm: bool) -> RunnerUnit:
    if row == "docs-audit":
        return docs_audit_unit(REPO)
    if row == "infra-plan":
        return infra_plan_unit(REPO, 42, HEAD)
    if row == "infra-apply":
        return infra_apply_unit(REPO, 42, HEAD)
    if row == "fix-checks":
        due = FixDue(pull=42, head=HEAD, check="lint", item=5)
        return fix_unit(REPO, due, attempt=1, confirm=confirm, suspend=False, now=NOW)
    conflict = FixConflictDue(pull=42, base="main", head=HEAD, item=5)
    return fix_conflict_unit(REPO, conflict, attempt=1, confirm=confirm, suspend=False, now=NOW)


@pytest.mark.parametrize("confirm", [False, True], ids=["plan", "confirm"])
@pytest.mark.parametrize(
    "row", ["docs-audit", "fix-checks", "fix-conflict", "infra-plan", "infra-apply"]
)
def test_each_container_of_a_phased_runner_job_accepts_its_args(row: str, confirm: bool) -> None:
    job = runner_job(phase_cronjob_template(RUNNER_TEMPLATE), _unit(row, confirm=confirm))

    assert parsed_phases(job) == PHASES
