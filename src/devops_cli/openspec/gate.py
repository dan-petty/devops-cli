"""The OpenSpec gate: what keeps a change folder valid and its tooling as committed (ADR 0010).

OpenSpec's own `validate` passes two changes that rewrite one requirement. Its configuration fails
quietly. So `devops openspec check` runs the pinned tool and reports every problem it finds: the
binary that `npm ci` installed in the checkout, else the `openspec` on PATH. It reads the version
that the binary prints first: a binary other than the one that the `package-lock.json` of the
checkout pins writes other skill text, so no other check runs. Then:

1. `openspec validate --all --strict`, which fails an unknown key in a change's `.openspec.yaml`.
2. `openspec validate --archived`, a separate run because `--archived` replaces `--all`, which
   fails an archived change with unticked tasks.
3. A regeneration of the skills under the isolated profile, compared with the tree.
4. `openspec instructions` for a probe change, failing on any output to standard error, where the
   tool warns with exit 0 about a rule it ignores or a context it drops.
5. The overlap check: no requirement is rewritten by two active changes.

In a dry run the gate starts no process: `plan_check` lists the commands it would run, from the
arguments that the real run uses.

The gate archives nothing and reads no git history. The pull request that closes a change archives
it. The tool refuses a delta it cannot apply. Checks 1 and 2 fail what the archive leaves wrong,
such as a placeholder Purpose or an unticked task. A tree with no change and no spec passes every
check vacuously.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final

from devops_cli.config.commands import BIN_OPENSPEC, build_openspec_cmd
from devops_cli.config.constants import (
    CONST_NPM_LOCKFILE,
    CONST_OPENSPEC_CHANGES_DIR,
    CONST_OPENSPEC_CONFIG_FILENAME,
    CONST_OPENSPEC_DIR,
    CONST_OPENSPEC_INSTRUCTION_ARTIFACTS,
    CONST_OPENSPEC_NPM_PACKAGE,
    CONST_OPENSPEC_PROBE_CHANGE,
    CONST_OPENSPEC_SCAFFOLD_MARKER,
)
from devops_cli.core.binaries import version_line
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import ToolExecutionError
from devops_cli.lang import MESSAGES
from devops_cli.openspec.overlap import (
    change_deltas,
    overlapping_deltas,
    show_args,
)
from devops_cli.openspec.skills import UPDATE_ARGS, skill_drift
from devops_cli.openspec.tool import (
    LIST_ARGS,
    OpenSpecTool,
    active_changes,
    isolated_environment,
    isolated_openspec,
    locked_version,
    output_of,
    settings_args,
)
from devops_cli.roadmap.stage.stage_change import (
    REQUIREMENT_MAX_CHARS as REQUIREMENT_MAX_CHARS,
)
from devops_cli.roadmap.stage.stage_change import (
    requirement_length_problem,
)

CONFIG_PATH = Path(CONST_OPENSPEC_DIR) / CONST_OPENSPEC_CONFIG_FILENAME
# The directories a dry run names in place of the real ones: the scratch configuration, the
# checkout, the scratch copy of the skills and the scratch probe, and an active change.
CONFIG_HOME_PLACEHOLDER = "<config-home>"
CHECKOUT_PLACEHOLDER = "<checkout>"
SKILLS_COPY_PLACEHOLDER = "<skills-copy>"
PROBE_PLACEHOLDER = "<probe>"
CHANGE_PLACEHOLDER = "<change>"
# The arguments of the run that prints the version of the command on PATH.
VERSION_ARGS: tuple[str, ...] = ("--version",)
# The arguments of the run that makes the probe change.
_PROBE_ARGS: tuple[str, ...] = ("new", "change", CONST_OPENSPEC_PROBE_CHANGE)


# Delta operations whose requirement texts merge into specs on archive and must fit REQUIREMENT_MAX_CHARS.
_LENGTH_CHECK_OPERATIONS: Final[frozenset[str]] = frozenset({"ADDED", "MODIFIED"})


class GateCheck(StrEnum):
    """The checks the gate runs, as a finding names them."""

    CONFIGURATION = "configuration"
    VERSION = "version"
    REQUIREMENT_LENGTH = "requirement length"
    VALIDATE = "validate"
    VALIDATE_ARCHIVED = "validate --archived"
    SKILLS = "skills"
    INSTRUCTIONS = "instructions"
    OVERLAP = "overlap"
    SCAFFOLD = "scaffold"


@dataclass(frozen=True)
class GateFinding:
    """One problem the gate found, and the check that found it."""

    check: GateCheck
    detail: str

    def line(self) -> str:
        """The finding as one report line."""
        return MESSAGES.openspec.finding_line.format(check=self.check, detail=self.detail)


# The arguments of the runs of checks 1 and 2, by the check each run is.
_VALIDATION_ARGS: dict[GateCheck, tuple[str, ...]] = {
    GateCheck.VALIDATE: ("validate", "--all", "--strict"),
    GateCheck.VALIDATE_ARCHIVED: ("validate", "--archived"),
}


def _instruction_args(artifact: str) -> tuple[str, ...]:
    """The arguments of the run that renders the instructions of `artifact` for the probe."""
    return ("instructions", artifact, "--change", CONST_OPENSPEC_PROBE_CHANGE, "--json")


def version_finding(tool: OpenSpecTool, root: Path) -> GateFinding | None:
    """The problem of a binary that is not at the version that the `package-lock.json` of the
    checkout at `root` pins: the version it prints, or that it printed none, or a lockfile that
    pins no OpenSpec. None when it prints the locked version. `check_openspec` and
    `devops openspec regenerate` both call it, so a write and a check read one version (#5375)."""
    locked = locked_version(root)
    if locked is None:
        return GateFinding(
            GateCheck.VERSION,
            MESSAGES.openspec.version_unpinned.format(
                lockfile=CONST_NPM_LOCKFILE, package=CONST_OPENSPEC_NPM_PACKAGE
            ),
        )
    version_run = tool.run(VERSION_ARGS, root)
    # A failing `--version` run can still leave partial or stale text on stdout (#5373).
    printed = version_line(version_run.stdout) if version_run.returncode == 0 else None
    path = tool.path
    if printed is None:
        return GateFinding(
            GateCheck.VERSION,
            MESSAGES.openspec.version_unreadable.format(
                path=path, locked=locked, hint=MESSAGES.openspec.missing_hint
            ),
        )
    if printed != locked:
        return GateFinding(
            GateCheck.VERSION,
            MESSAGES.openspec.version_differs.format(
                path=path, version=printed, locked=locked, hint=MESSAGES.openspec.missing_hint
            ),
        )
    return None


def _validation_findings(tool: OpenSpecTool, root: Path) -> list[GateFinding]:
    """Checks 1 and 2: every change, spec and archived change validates."""
    return [
        GateFinding(check, output_of(run))
        for check, args in _VALIDATION_ARGS.items()
        if (run := tool.run(args, root)).returncode != 0
    ]


def _skill_findings(tool: OpenSpecTool, root: Path) -> list[GateFinding]:
    """Check 3: the committed skills are what a regeneration writes."""
    return [GateFinding(GateCheck.SKILLS, drift) for drift in skill_drift(tool, root)]


def _instruction_report(run: subprocess.CompletedProcess[str]) -> str:
    """What an `openspec instructions` run reports as wrong: its standard error, which the tool
    uses for the warnings it exits 0 after, else its output when it failed."""
    return run.stderr.strip() or (output_of(run) if run.returncode else "")


def _instruction_findings(tool: OpenSpecTool, root: Path) -> list[GateFinding]:
    """Check 4: a probe change gets the instructions of every artifact with nothing on standard
    error. Only the configuration is copied, so the probe leaves the tree alone."""
    with tempfile.TemporaryDirectory(prefix="openspec-probe-") as scratch:
        probe = Path(scratch)
        (probe / CONST_OPENSPEC_DIR).mkdir()
        (probe / CONFIG_PATH).write_bytes((root / CONFIG_PATH).read_bytes())
        tool.run_checked(_PROBE_ARGS, probe)
        runs = [
            tool.run(_instruction_args(artifact), probe)
            for artifact in CONST_OPENSPEC_INSTRUCTION_ARTIFACTS
        ]
    reports = dict.fromkeys(line for run in runs for line in _instruction_report(run).splitlines())
    return [GateFinding(GateCheck.INSTRUCTIONS, "\n".join(reports))] if reports else []


def _requirement_length_findings(
    deltas_by_change: Mapping[str, Sequence[Mapping[str, Any]]],
) -> list[GateFinding]:
    """Each ADDED or MODIFIED requirement whose text exceeds `REQUIREMENT_MAX_CHARS` (#5378)."""
    findings: list[GateFinding] = []
    for deltas in deltas_by_change.values():
        for delta in deltas:
            if delta.get("operation") not in _LENGTH_CHECK_OPERATIONS:
                continue
            requirement = delta.get("requirement")
            if not isinstance(requirement, Mapping):
                continue
            problem = requirement_length_problem(
                str(requirement.get("name") or ""),
                str(requirement.get("text") or ""),
            )
            if problem is not None:
                findings.append(GateFinding(GateCheck.REQUIREMENT_LENGTH, problem))
    return findings


def _overlap_findings(
    deltas_by_change: Mapping[str, Sequence[Mapping[str, Any]]],
    unreadable: ToolExecutionError | None,
) -> list[GateFinding]:
    """Check 5: no requirement is rewritten by two active changes."""
    if unreadable is not None:
        return [GateFinding(GateCheck.OVERLAP, str(unreadable))]
    return [
        GateFinding(
            GateCheck.OVERLAP,
            MESSAGES.openspec.overlap.format(
                spec=overlap.capability,
                requirement=overlap.requirement,
                changes=", ".join(
                    f"{change} ({operation})" for change, operation in overlap.rewrites
                ),
            ),
        )
        for overlap in overlapping_deltas(deltas_by_change)
    ]


def _scaffold_findings(root: Path) -> list[GateFinding]:
    """Check 6: no active change file holds the scaffold marker."""
    changes_dir = root / CONST_OPENSPEC_CHANGES_DIR
    if not changes_dir.is_dir():
        return []
    findings: list[GateFinding] = []
    for change_path in sorted(changes_dir.iterdir()):
        if not change_path.is_dir() or change_path.name == "archive":
            continue
        for file_path in sorted(change_path.rglob("*")):
            if not file_path.is_file():
                continue
            try:
                content = file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError, OSError:
                continue
            lines = content.splitlines()
            if any(line.strip().endswith(CONST_OPENSPEC_SCAFFOLD_MARKER) for line in lines):
                rel = file_path.relative_to(root).as_posix()
                findings.append(
                    GateFinding(
                        GateCheck.SCAFFOLD,
                        MESSAGES.openspec.scaffold_marker_present.format(path=rel),
                    )
                )
    return findings


def check_openspec(root: Path) -> list[GateFinding]:
    """Every problem the checks find in the checkout at `root`; none when it is sound. A
    checkout with no `openspec/config.yaml` has nothing to check, and that is the one problem.

    Raises `DependencyError` naming the install command when the checkout has no `openspec` from
    `npm ci` and PATH has none.
    """
    if not (root / CONFIG_PATH).is_file():
        missing = MESSAGES.openspec.config_missing.format(path=CONFIG_PATH.as_posix())
        return [GateFinding(GateCheck.CONFIGURATION, missing)]
    with isolated_openspec(root) as tool:
        version_problem = version_finding(tool, root)
        if version_problem is not None:
            return [version_problem]
        changes = active_changes(tool, root)
        deltas_by_change: dict[str, list[dict[str, Any]]] = {}
        delta_error: ToolExecutionError | None = None
        try:
            deltas_by_change = change_deltas(tool, root, changes)
        except ToolExecutionError as unreadable:
            delta_error = unreadable
        return [
            *_requirement_length_findings(deltas_by_change),
            *_validation_findings(tool, root),
            *_skill_findings(tool, root),
            *_instruction_findings(tool, root),
            *_overlap_findings(deltas_by_change, delta_error),
            *_scaffold_findings(root),
        ]


def _planned(args: tuple[str, ...], directory: str, repeat: str = "") -> PlannedRequest:
    """The run of `openspec <args>` in `directory` under the isolated configuration, as a dry run
    lists it."""
    return PlannedRequest(
        method=BIN_OPENSPEC,
        target=directory,
        argv=tuple(build_openspec_cmd(*args)),
        env=tuple(isolated_environment(CONFIG_HOME_PLACEHOLDER).items()),
        repeat=repeat,
    )


def plan_check() -> list[PlannedRequest]:
    """The `openspec` commands that `check_openspec` runs, in order, as a dry run lists them. Each
    has the variables that the run sets and the directory that it runs in, a scratch directory as a
    named placeholder. The `show` command of the overlap check runs once for each active change."""
    return [
        *(_planned(args, CONFIG_HOME_PLACEHOLDER) for args in settings_args()),
        _planned(VERSION_ARGS, CHECKOUT_PLACEHOLDER),
        _planned(LIST_ARGS, CHECKOUT_PLACEHOLDER),
        *(_planned(args, CHECKOUT_PLACEHOLDER) for args in _VALIDATION_ARGS.values()),
        _planned(UPDATE_ARGS, SKILLS_COPY_PLACEHOLDER),
        _planned(_PROBE_ARGS, PROBE_PLACEHOLDER),
        *(
            _planned(_instruction_args(artifact), PROBE_PLACEHOLDER)
            for artifact in CONST_OPENSPEC_INSTRUCTION_ARTIFACTS
        ),
        _planned(
            show_args(CHANGE_PLACEHOLDER),
            CHECKOUT_PLACEHOLDER,
            repeat=MESSAGES.openspec.check_dry_run_each_change,
        ),
    ]
