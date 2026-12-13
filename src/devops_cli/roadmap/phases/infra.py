"""The input and the outputs of the phases of the infra rows (#9286).

`prepare` clones the infra repository into `work/infra` and writes `work/infra-state.json`: the
repository, the ref as the plan records it, the commit that `prepare` resolved and, for an apply,
where `origin` holds that commit. The agent phase writes `out/infra-plan.json` or
`out/infra-apply.json`, which `publish` reads as data with a size limit, as the other phased steps
read their outputs. Each model forbids a key outside it, and `publish` refuses an output of another
repository.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field

from devops_cli.config.constants import (
    CONST_ROADMAP_INFRA_APPLY_OUTPUT_FILE,
    CONST_ROADMAP_INFRA_OUTPUT_MAX_BYTES,
    CONST_ROADMAP_INFRA_PLAN_OUTPUT_FILE,
    CONST_ROADMAP_INFRA_STATE_FILE,
)
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.models.infra import ApplyReport, InfraPlan, ReadCommit
from devops_cli.roadmap.phases.files import (
    OutputModel,
    RunFolders,
    read_run_file,
    write_json,
)


class InfraPhaseInput(OutputModel):
    """`work/infra-state.json`: what `prepare` resolved for the later phases."""

    repo: str = Field(description="The GitHub repository of the infra repo, as owner/name")
    ref: str = Field(description="The ref as the plan records it, such as origin/main")
    commit: str = Field(description="The commit that prepare resolved and checked out")
    origin_hold: str = Field(
        default="",
        description="Where origin holds the commit, for an apply; empty for a plan",
    )


class InfraPlanOutput(OutputModel):
    """`out/infra-plan.json`: the plan of the agent phase and the commit that it read."""

    repo: str = Field(description="The GitHub repository of the infra repo, as owner/name")
    plan: InfraPlan = Field(description="The plan record of the run")
    read: ReadCommit = Field(description="The commit that the plan read")


class InfraApplyOutput(OutputModel):
    """`out/infra-apply.json`: the plan of the agent phase, its read, and the apply report when the
    apply ran."""

    repo: str = Field(description="The GitHub repository of the infra repo, as owner/name")
    plan: InfraPlan = Field(description="The plan record of the run")
    read: ReadCommit = Field(description="The commit that the plan read")
    report: ApplyReport | None = Field(
        default=None, description="The report of the apply; none when the plan failed"
    )


def write_input(folders: RunFolders, held: InfraPhaseInput) -> None:
    """Write the state file of `prepare` in the `work/` folder of the run."""
    write_json(folders.make().work / CONST_ROADMAP_INFRA_STATE_FILE, held)


def read_input(folders: RunFolders) -> InfraPhaseInput:
    """The state file of `prepare`, read as data."""
    return _read(folders, folders.work, CONST_ROADMAP_INFRA_STATE_FILE, InfraPhaseInput)


def write_output(folders: RunFolders, name: str, output: OutputModel) -> None:
    """Write an output of the agent phase in a new `out/` folder of the run."""
    write_json(folders.make_out() / name, output)


def read_plan_output(folders: RunFolders, repo: str) -> InfraPlanOutput:
    """`out/infra-plan.json`, read as data, after the check of the repository."""
    output = _read(folders, folders.out, CONST_ROADMAP_INFRA_PLAN_OUTPUT_FILE, InfraPlanOutput)
    _check_repo(CONST_ROADMAP_INFRA_PLAN_OUTPUT_FILE, output.repo, repo)
    return output


def read_apply_output(folders: RunFolders, repo: str) -> InfraApplyOutput:
    """`out/infra-apply.json`, read as data, after the check of the repository."""
    output = _read(folders, folders.out, CONST_ROADMAP_INFRA_APPLY_OUTPUT_FILE, InfraApplyOutput)
    _check_repo(CONST_ROADMAP_INFRA_APPLY_OUTPUT_FILE, output.repo, repo)
    return output


def _read[T: OutputModel](folders: RunFolders, folder: Path, name: str, model: type[T]) -> T:
    """The file `name` of `folder`, a folder of the run, read as data and as a model of this step."""
    data = read_run_file(folders, folder, name, limit=CONST_ROADMAP_INFRA_OUTPUT_MAX_BYTES)
    try:
        return model.model_validate_json(data)
    except ValueError as exc:
        raise PhaseOutputError(f"The output `{name}` is not of its model") from exc


def _check_repo(name: str, held: str, repo: str) -> None:
    """Refuse an output of another repository, and the message names the file."""
    if RepoRef(held) != RepoRef(repo):
        raise PhaseOutputError(f"The output `{name}` holds a record of another repository")


__all__ = [
    "InfraApplyOutput",
    "InfraPhaseInput",
    "InfraPlanOutput",
    "read_apply_output",
    "read_input",
    "read_plan_output",
    "write_input",
    "write_output",
]
