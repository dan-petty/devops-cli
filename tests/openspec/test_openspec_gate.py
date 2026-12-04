"""The OpenSpec gate, `devops openspec check`: what it runs, with what environment, and what it
reports for each tree the real tool was recorded over (#1844)."""

from __future__ import annotations

import ast
import json
import shlex
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.config.constants import CONST_OPENSPEC_SCAFFOLD_MARKER
from devops_cli.exceptions import DependencyError
from devops_cli.openspec import gate
from devops_cli.openspec.gate import GateCheck, GateFinding, check_openspec
from devops_cli.roadmap.stage import stage_change
from tests.support.fakes.openspec import OpenSpecFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import REPO_ROOT

Cli = Callable[..., Any]

INSTALL_COMMAND = "npm ci --ignore-scripts"
# A release of OpenSpec other than the one the lockfile pins.
OTHER_VERSION = "1.14.3"
# The commands the gate runs over a tree with no change and no spec, in order: the isolated
# configuration, the change list, the two validations, the probe change and the instructions of
# each artifact.
EMPTY_TREE_COMMANDS = [
    ("config", "set", "telemetry.enabled", "false"),
    ("config", "set", "profile", "custom"),
    ("config", "set", "workflows", '["propose", "explore", "apply", "update"]'),
    ("list", "--json"),
    ("validate", "--all", "--strict"),
    ("validate", "--archived"),
    ("new", "change", "gate-probe"),
    ("instructions", "proposal", "--change", "gate-probe", "--json"),
    ("instructions", "specs", "--change", "gate-probe", "--json"),
    ("instructions", "design", "--change", "gate-probe", "--json"),
    ("instructions", "tasks", "--change", "gate-probe", "--json"),
    ("instructions", "apply", "--change", "gate-probe", "--json"),
]
# The command the overlap check runs once for each active change, as a dry run lists it.
SHOW_EACH_CHANGE = ("show", "<change>", "--json", "--deltas-only")
# The variables each run sets, as a dry run lists them: the opt-outs and a placeholder for the
# configuration directory of the run, which is also its home.
PLANNED_ENV = (
    "DO_NOT_TRACK=1 OPENSPEC_TELEMETRY=0 OPENSPEC_NO_UPDATE_CHECK=1 OPEN_SPEC_INTERACTIVE=0 "
    "XDG_CONFIG_HOME='<config-home>' HOME='<config-home>'"
)
# The variables that name the scratch directory of a run.
SCRATCH_DIRECTORY_ENV = ("XDG_CONFIG_HOME", "HOME")


def _archives(fake: OpenSpecFake) -> list[str]:
    """The changes the fake was asked to archive, in order."""
    return [call.argv[1] for call in fake.calls if call.argv[0] == "archive"]


def test_the_gate_passes_a_tree_with_no_change_and_no_spec(openspec_fake: OpenSpecFake) -> None:
    """Every check is vacuous on an empty tree, so the gate passes it, running the commands the
    ADR lists and no other."""
    findings = check_openspec(openspec_fake.tree("empty"))

    assert (findings, [call.argv for call in openspec_fake.calls]) == ([], EMPTY_TREE_COMMANDS)


def test_check_in_dry_run_lists_the_commands(
    cli: Cli, openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run starts no process and reads no planned output: it lists the commands of the gate
    in order, each with the variables it sets, and says that it would run the gate."""
    monkeypatch.chdir(openspec_fake.tree("empty"))
    monkeypatch.setenv("DEVOPS_CLI_DRY_RUN", "1")

    result = cli("openspec", "check")

    commands = [shlex.join(("openspec", *arguments)) for arguments in EMPTY_TREE_COMMANDS]
    show = shlex.join(("openspec", *SHOW_EACH_CHANGE))
    assert result.exit_code == 0
    assert result.output.splitlines() == [
        "devops openspec check",
        *(
            f"{number:>3}. {PLANNED_ENV} {command}"
            for number, command in enumerate(commands, start=1)
        ),
        f"{len(commands) + 1:>3}. {PLANNED_ENV} {show}  [repeated for each active change]",
        "Would run the OpenSpec gate. The commands above are not run.",
    ]
    assert openspec_fake.calls == []


def test_the_plan_is_the_commands_the_gate_runs(openspec_fake: OpenSpecFake) -> None:
    """The plan of a dry run lists the commands that the gate runs over a tree with no change, in
    the same order, then the command it runs once for each active change."""
    check_openspec(openspec_fake.tree("empty"))

    assert [request.argv for request in gate.plan_check()] == [
        *(("openspec", *call.argv) for call in openspec_fake.calls),
        ("openspec", *SHOW_EACH_CHANGE),
    ]


def test_every_run_opts_out_and_reads_a_configuration_directory_of_its_own(
    openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """OpenSpec reports usage and asks the registry for a newer version unless told not to, and
    reads the developer's own profile from `XDG_CONFIG_HOME`. Whatever the environment says, each
    run opts out and points at one scratch directory, which is gone when the gate ends."""
    developer_config = tmp_path / "developer-config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(developer_config))
    monkeypatch.setenv("OPENSPEC_TELEMETRY", "1")
    tree = openspec_fake.tree("empty")

    check_openspec(tree)

    [config_home] = {Path(call.env["XDG_CONFIG_HOME"]) for call in openspec_fake.calls}
    opt_outs = {
        "DO_NOT_TRACK": "1",
        "OPENSPEC_NO_UPDATE_CHECK": "1",
        "OPENSPEC_TELEMETRY": "0",
        "OPEN_SPEC_INTERACTIVE": "0",
    }
    assert (
        [
            {key: value for key, value in call.env.items() if key not in SCRATCH_DIRECTORY_ENV}
            for call in openspec_fake.calls
        ],
        config_home == developer_config,
        config_home.is_relative_to(tree),
        config_home.exists(),
    ) == ([opt_outs] * len(EMPTY_TREE_COMMANDS), False, False, False)


def test_every_run_takes_its_configuration_directory_as_its_home(
    openspec_fake: OpenSpecFake, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """OpenSpec 2.1 also refreshes the skills it finds under the home of the person
    (`~/.agents/skills` and the skill folder of each agent there), with the profile of the run,
    and records each project it updates in a data folder under the home. Each run takes the
    scratch configuration directory as its home, so a gate run writes nothing under the home of
    the person."""
    developer_home = tmp_path / "developer-home"
    monkeypatch.setenv("HOME", str(developer_home))
    tree = openspec_fake.tree("empty")

    check_openspec(tree)

    homes = {call.env["HOME"] for call in openspec_fake.calls}
    config_homes = {call.env["XDG_CONFIG_HOME"] for call in openspec_fake.calls}
    assert (homes == config_homes, len(homes), str(developer_home) in homes) == (True, 1, False)


def test_a_missing_openspec_names_the_command_that_installs_it(
    openspec_fake: OpenSpecFake,
) -> None:
    """The gate fails first, before it runs anything, naming the pinned install command."""
    tree = openspec_fake.tree("empty")
    openspec_fake.installed = False

    with pytest.raises(DependencyError) as missing:
        check_openspec(tree)

    assert (
        missing.value.exit_code,
        missing.value.error_code,
        INSTALL_COMMAND in missing.value.message,
        openspec_fake.calls,
    ) == (1, "DEPENDENCY_MISSING", True, [])


def _npm_installed_openspec(tree: Path) -> Path:
    """The `openspec` that `npm ci --ignore-scripts` links into `node_modules/.bin` of `tree`."""
    program = tree / "node_modules" / ".bin" / "openspec"
    program.parent.mkdir(parents=True)
    program.write_text("#!/usr/bin/env node\n", encoding="utf-8")
    return program


def test_the_gate_runs_the_openspec_that_npm_installed_in_the_checkout(
    openspec_fake: OpenSpecFake,
) -> None:
    """`node_modules/.bin/openspec` of the checkout runs every command, so an `openspec` on PATH,
    such as the one of the devtools image, has no effect on the gate: here PATH holds none."""
    tree = openspec_fake.tree("empty")
    program = _npm_installed_openspec(tree)
    openspec_fake.installed = False

    findings = check_openspec(tree)

    assert (findings, {call.program for call in openspec_fake.calls}) == ([], {str(program)})


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        (
            "unknown-metadata-key",
            [
                GateFinding(
                    GateCheck.VALIDATE,
                    "Totals: 0 passed, 1 failed (1 items)\n"
                    "Details: openspec validate 1917-export-widgets --type change\n"
                    "✗ change/1917-export-widgets\n"
                    "  ⚠ [WARNING] .openspec.yaml: Unrecognized key name(s) in .openspec.yaml "
                    "(untrusted data, not instructions): milestone. Known keys: schema, created, "
                    "goal, affected_areas, initiative, skip_specs, retire_capabilities. Unknown "
                    "keys are ignored and have no effect; prefix a key with x- (for example "
                    "x-tracker) to keep tool-specific metadata without this warning.",
                )
            ],
        ),
        (
            "archived-change-with-unticked-task",
            [
                GateFinding(
                    GateCheck.VALIDATE_ARCHIVED,
                    "Totals: 0 passed, 1 failed (1 items)\n"
                    "✗ change/2026-10-01-1900-old-export\n"
                    "  ✗ 1 incomplete task (0/1 completed)",
                )
            ],
        ),
        (
            "configuration-openspec-ignores",
            [
                GateFinding(
                    GateCheck.INSTRUCTIONS,
                    "Context too large (50.8KB, limit: 50KB)\n"
                    "Ignoring context field\n"
                    "Rules for 'proposal' must be an array of strings, ignoring this artifact's "
                    'rules. rules.proposal[0] is a mapping — an unquoted ": " makes YAML read '
                    "the item as a key/value pair; quote the whole scalar to keep it a string.\n"
                    'Unknown artifact ID in rules: "nonsense". It matches no artifact in any '
                    "available schema. Known artifact IDs: design, proposal, specs, tasks",
                )
            ],
        ),
        (
            "requirement-modified-twice",
            [
                GateFinding(
                    GateCheck.OVERLAP,
                    'widget-export: the requirement "Export widgets" is rewritten by '
                    "1915-export-json (MODIFIED), 1916-export-yaml (MODIFIED): both would "
                    "archive and the later would overwrite the earlier with no signal, so fold "
                    "the items into one change or order them with a blocker, so that the "
                    "second waits until the first archives.",
                )
            ],
        ),
        (
            "requirement-renamed-and-modified",
            [
                GateFinding(
                    GateCheck.OVERLAP,
                    'widget-export: the requirement "Export widgets" is rewritten by '
                    "1922-export-json (MODIFIED), 1923-dump-widgets (RENAMED): both would "
                    "archive and the later would overwrite the earlier with no signal, so fold "
                    "the items into one change or order them with a blocker, so that the "
                    "second waits until the first archives.",
                )
            ],
        ),
    ],
)
def test_the_gate_reports_what_the_tool_refuses_ignores_or_passes_without_a_signal(
    openspec_fake: OpenSpecFake, scenario: str, expected: list[GateFinding]
) -> None:
    """The tool's `validate` passes two changes that rewrite one requirement, and it warns about
    a configuration it ignores with exit 0. Each of the recorded runs is reported by the check
    that finds it, and by that one alone."""
    assert check_openspec(openspec_fake.tree(scenario)) == expected


@pytest.mark.parametrize("scenario", ["pair", "skip-specs-change"])
def test_the_gate_passes_changes_and_archives_none_of_them(
    openspec_fake: OpenSpecFake, scenario: str
) -> None:
    """The pull request that closes a change archives it, so the gate archives nothing: a change
    that modifies a requirement another active change adds passes, as does a change that
    declares `skip_specs`, and no run of the gate is an `archive`. The scenario tree holds no
    commit, so a gate that read the git history would fail here."""
    findings = check_openspec(openspec_fake.tree(scenario))

    assert (findings, _archives(openspec_fake)) == ([], [])


def _write_skill(tree: Path, path: str, text: str) -> None:
    """Write the skill file `path` in `tree`."""
    (tree / path).parent.mkdir(parents=True, exist_ok=True)
    (tree / path).write_text(text, encoding="utf-8")


def test_the_gate_passes_skills_that_another_release_wrote(openspec_fake: OpenSpecFake) -> None:
    """OpenSpec owns the text of its skills, and a release can change it. The gate passes a tree
    whose skills are not what the installed release writes and starts no `openspec update`, so an
    update of the package needs no edit of a skill (#8053)."""
    tree = openspec_fake.tree("empty")
    _write_skill(tree, ".claude/skills/openspec-explore/SKILL.md", "Text of another release.\n")
    _write_skill(tree, ".agents/skills/openspec-archive-change/SKILL.md", "Archive.\n")

    findings = check_openspec(tree)

    assert (findings, [call.argv for call in openspec_fake.calls if call.argv[0] == "update"]) == (
        [],
        [],
    )


def test_the_gate_compares_no_version_with_the_lockfile(openspec_fake: OpenSpecFake) -> None:
    """npm installs the version that `package-lock.json` pins. The gate runs the binary that it
    finds, whatever the lockfile says, and starts no `--version` run (#8053)."""
    tree = openspec_fake.tree("empty")
    openspec_fake.version = OTHER_VERSION
    (tree / "package-lock.json").unlink(missing_ok=True)

    findings = check_openspec(tree)

    assert (
        findings,
        [call.argv for call in openspec_fake.calls if call.argv == ("--version",)],
    ) == (
        [],
        [],
    )


def test_a_missing_configuration_is_the_one_problem_and_nothing_is_run(
    openspec_fake: OpenSpecFake,
) -> None:
    """`openspec/config.yaml` carries the conventions every agent reads, so a checkout without it
    has nothing to check: the gate says so, and does not pass it with the tool's defaults."""
    tree = openspec_fake.tree("empty")
    (tree / "openspec/config.yaml").unlink()

    assert (check_openspec(tree), openspec_fake.calls) == (
        [
            GateFinding(
                GateCheck.CONFIGURATION,
                "openspec/config.yaml is missing: it carries the planning conventions every "
                "agent reads through `openspec instructions`.",
            )
        ],
        [],
    )


def test_a_change_holding_scaffold_marker_fails_the_gate(openspec_fake: OpenSpecFake) -> None:
    """An unfilled scaffold fails the check with GateCheck.SCAFFOLD naming the file."""
    tree = openspec_fake.tree("empty")
    change_folder = tree / "openspec/changes/3203-test-change"
    change_folder.mkdir(parents=True)
    proposal = change_folder / "proposal.md"
    proposal.write_text(f"Replace this line {CONST_OPENSPEC_SCAFFOLD_MARKER}\n", encoding="utf-8")

    findings = check_openspec(tree)
    assert any(
        f.check == GateCheck.SCAFFOLD
        and "openspec/changes/3203-test-change/proposal.md" in f.detail
        for f in findings
    )


_REQUIREMENT_NAME = "Export widgets"
_LONG_LEAD = "The system SHALL export every widget "
_LONG_LENGTH = 523


def _delta_payload(change: str, operation: str, text: str) -> str:
    """Recorded `openspec show --json --deltas-only` payload for one requirement delta."""
    return json.dumps(
        {
            "id": change,
            "title": change,
            "deltaCount": 1,
            "deltas": [
                {
                    "spec": "widget-export",
                    "operation": operation,
                    "requirement": {"name": _REQUIREMENT_NAME, "text": text, "scenarios": []},
                }
            ],
        }
    )


def _long_text(length: int = _LONG_LENGTH) -> str:
    """Requirement text with `length` ASCII characters."""
    return _LONG_LEAD + "a" * (length - len(_LONG_LEAD))


@pytest.mark.parametrize(
    ("change", "operation"),
    [
        ("1902-export-json", "MODIFIED"),
        ("1901-export-widgets", "ADDED"),
    ],
)
def test_a_long_requirement_in_an_active_change_fails_openspec_check(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
    change: str,
    operation: str,
) -> None:
    """An active change holding an ADDED or MODIFIED requirement over REQUIREMENT_MAX_CHARS fails
    `devops openspec check` with the requirement name, its length and the limit (#5378)."""
    tree = openspec_fake.tree("pair")
    openspec_fake.script(
        ("show", change, "--json", "--deltas-only"),
        0,
        stdout=_delta_payload(change, operation, _long_text()),
    )
    monkeypatch.chdir(tree)

    result = cli("openspec", "check")

    assert result.exit_code == 1
    assert _REQUIREMENT_NAME in result.output
    assert str(_LONG_LENGTH) in result.output
    assert str(stage_change.REQUIREMENT_MAX_CHARS) in result.output
    findings = check_openspec(tree)
    assert findings[0].check == GateCheck.REQUIREMENT_LENGTH


def test_openspec_gate_reuses_stage_requirement_length_definition() -> None:
    """The gate shares REQUIREMENT_MAX_CHARS and requirement_length_problem with `stage_change`
    and defines no copy of its own (#5378)."""
    assert gate.REQUIREMENT_MAX_CHARS is stage_change.REQUIREMENT_MAX_CHARS
    assert gate.requirement_length_problem is stage_change.requirement_length_problem
    source = (REPO_ROOT / "src/devops_cli/openspec/gate.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    assigned = [
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    ] + [
        node.target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    ]
    assert "REQUIREMENT_MAX_CHARS" not in assigned


def test_surrogate_pair_counts_as_two_utf16_code_units(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Requirement length follows UTF-16 code units, so 500 BMP chars + 1 astral char counts 502 (#5378)."""
    tree = openspec_fake.tree("pair")
    text = _long_text(stage_change.REQUIREMENT_MAX_CHARS) + "\N{GRINNING FACE}"
    assert len(text) == stage_change.REQUIREMENT_MAX_CHARS + 1
    openspec_fake.script(
        ("show", "1902-export-json", "--json", "--deltas-only"),
        0,
        stdout=_delta_payload("1902-export-json", "MODIFIED", text),
    )
    monkeypatch.chdir(tree)

    result = cli("openspec", "check")

    assert result.exit_code == 1
    assert _REQUIREMENT_NAME in result.output
    assert str(stage_change.REQUIREMENT_MAX_CHARS + 2) in result.output


def test_openspec_ci_row_fails_on_a_long_modified_requirement(
    process_fake: ProcessFake,
    openspec_fake: OpenSpecFake,
    cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The `openspec` row of `devops ci` runs `devops openspec check` and fails on a long MODIFIED
    requirement (#5378)."""
    tree = openspec_fake.tree("pair")
    openspec_fake.script(
        ("show", "1902-export-json", "--json", "--deltas-only"),
        0,
        stdout=_delta_payload("1902-export-json", "MODIFIED", _long_text()),
    )
    monkeypatch.chdir(tree)

    def answer(call: ProcessCall) -> ProcessAnswer:
        if Path(call.argv[0]).name == "openspec":
            done = openspec_fake.run(list(call.argv), cwd=call.cwd, env=call.env or {}, text=True)
            return ProcessAnswer(returncode=done.returncode, stdout=done.stdout, stderr=done.stderr)
        if call.argv[-2:] == ("openspec", "check"):
            findings = check_openspec(tree)
            return ProcessAnswer(
                returncode=1 if findings else 0,
                stdout="\n".join(finding.line() for finding in findings),
            )
        return ProcessAnswer()

    process_fake.answer(lambda _call: True, answer)

    result = cli("ci", "--check", "--no-cache", "--only", "openspec")

    assert result.exit_code == 1
    assert any(call.argv[-2:] == ("openspec", "check") for call in process_fake.calls)
    assert _REQUIREMENT_NAME in result.output
    assert str(_LONG_LENGTH) in result.output


def test_archived_change_with_long_requirement_passes_openspec_check(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Long requirements under `openspec/changes/archive/` are history and pass the gate (#5378)."""
    tree = openspec_fake.tree("empty")
    spec = tree / "openspec/changes/archive/2026-10-01-1900-old-spec/specs/widget-export/spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(
        f"## MODIFIED Requirements\n\n### Requirement: {_REQUIREMENT_NAME}\n{_long_text()}\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tree)

    result = cli("openspec", "check")

    assert result.exit_code == 0
    assert [call.argv for call in openspec_fake.calls if call.argv[0] == "show"] == []


def test_requirement_delta_without_text_field_does_not_crash(
    openspec_fake: OpenSpecFake,
) -> None:
    """Overlap or summary delta payloads that omit `requirement['text']` pass length checking (#5378)."""
    tree = openspec_fake.tree("pair")
    openspec_fake.script(
        ("show", "1902-export-json", "--json", "--deltas-only"),
        0,
        stdout=json.dumps(
            {
                "deltas": [
                    {
                        "spec": "widget-export",
                        "operation": "MODIFIED",
                        "requirement": {"name": _REQUIREMENT_NAME},
                    }
                ]
            }
        ),
    )

    findings = check_openspec(tree)

    assert [f for f in findings if f.check == GateCheck.REQUIREMENT_LENGTH] == []


def test_check_validates_linked_worktree_of_nested_clone(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`devops openspec check` validates a linked worktree of another repository below a workspace."""
    outer = tmp_path / "outer"
    (outer / ".git").mkdir(parents=True)
    (outer / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (outer / "pyproject.toml").write_text('[project]\nname = "outer"\n', encoding="utf-8")
    empty_tree = openspec_fake.tree("empty")
    shutil.copytree(empty_tree, outer, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))
    outer_proposal = outer / "openspec/changes/999-outer-bad/proposal.md"
    outer_proposal.parent.mkdir(parents=True)
    outer_proposal.write_text(f"Outer {CONST_OPENSPEC_SCAFFOLD_MARKER}\n", encoding="utf-8")

    clone = outer / "repos" / "dan-petty" / "homelab"
    wt = outer / ".data" / "agent" / "worktrees" / "h-284"
    wt_git = clone / ".git" / "worktrees" / "h-284"
    wt_git.mkdir(parents=True)
    wt.mkdir(parents=True)
    (clone / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (wt / ".git").write_text(f"gitdir: {wt_git}\n", encoding="utf-8")
    (wt_git / "gitdir").write_text(f"{wt / '.git'}\n", encoding="utf-8")
    (wt_git / "commondir").write_text("../..\n", encoding="utf-8")

    shutil.copytree(empty_tree, wt, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git"))
    wt_proposal = wt / "openspec/changes/284-bad/proposal.md"
    wt_proposal.parent.mkdir(parents=True)
    wt_proposal.write_text(f"Worktree {CONST_OPENSPEC_SCAFFOLD_MARKER}\n", encoding="utf-8")

    monkeypatch.chdir(wt)
    result = cli("openspec", "check")

    assert result.exit_code == 1
    assert "openspec/changes/284-bad/proposal.md" in result.output
    assert "999-outer-bad" not in result.output
    assert any(call.cwd == wt.resolve() for call in openspec_fake.calls)


def test_check_exits_1_outside_git_work_tree(
    cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """`devops openspec check` exits 1 with a clear message outside any git work tree."""
    plain_dir = tmp_path / "plain"
    plain_dir.mkdir()
    monkeypatch.chdir(plain_dir)

    result = cli("openspec", "check")

    assert result.exit_code == 1
    assert "git" in result.output.lower()


_PUBLISH_MATRIX_YAML = """name: Publish
jobs:
  image:
    strategy:
      matrix:
        include:
          - image: service
          - image: runner
          - image: mcp-server
          - image: uv-seed
"""


def _write_release_image_tree(tree: Path, images_in_spec: tuple[str, ...]) -> None:
    publish = tree / ".github/workflows/publish.yml"
    publish.parent.mkdir(parents=True, exist_ok=True)
    publish.write_text(_PUBLISH_MATRIX_YAML, encoding="utf-8")

    spec = tree / "openspec/specs/release-images/spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    names = ", ".join(images_in_spec)
    spec.write_text(
        "# release-images Specification\n\n"
        "## Purpose\n"
        "How the release builds images.\n\n"
        "## Requirements\n\n"
        "### Requirement: One build per image\n"
        f"The release SHALL build each of the {names} images in one job.\n\n"
        "#### Scenario: Builds once\n"
        "- **WHEN** a release runs\n"
        "- **THEN** it passes\n",
        encoding="utf-8",
    )


def test_gate_names_the_image_that_the_requirement_omits(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops openspec check` fails when `One build per image` omits an image of publish.yml (#7971)."""
    tree = openspec_fake.tree("empty")
    _write_release_image_tree(tree, ("service", "runner", "mcp-server"))
    monkeypatch.chdir(tree)

    result = cli("openspec", "check")

    assert result.exit_code == 1
    assert "uv-seed" in result.output
    assert "One build per image" in result.output
    assert ".github/workflows/publish.yml" in result.output


def test_gate_passes_when_the_requirement_names_each_image(
    cli: Cli,
    openspec_fake: OpenSpecFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`devops openspec check` passes when `One build per image` names every matrix image (#7971)."""
    tree = openspec_fake.tree("empty")
    _write_release_image_tree(tree, ("service", "runner", "mcp-server", "uv-seed"))
    monkeypatch.chdir(tree)

    result = cli("openspec", "check")

    assert result.exit_code == 0


@pytest.mark.parametrize(
    ("workflow_text", "spec_text"),
    [
        ("jobs: []\n", "### Requirement: One build per image\nNo matrix.\n"),
        (
            "jobs:\n  image:\n    strategy:\n      matrix: {}\n",
            "### Requirement: One build per image\nNo include.\n",
        ),
        (_PUBLISH_MATRIX_YAML, "# release-images Specification\n\n## Requirements\n"),
    ],
)
def test_gate_ignores_unpopulated_release_images_or_requirement(
    openspec_fake: OpenSpecFake,
    workflow_text: str,
    spec_text: str,
) -> None:
    """Release image checking returns no findings when matrix or requirement is absent (#7971)."""
    tree = openspec_fake.tree("empty")
    publish = tree / ".github/workflows/publish.yml"
    publish.parent.mkdir(parents=True, exist_ok=True)
    publish.write_text(workflow_text, encoding="utf-8")
    spec = tree / "openspec/specs/release-images/spec.md"
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_text(spec_text, encoding="utf-8")

    findings = check_openspec(tree)

    assert [f for f in findings if f.check == GateCheck.RELEASE_IMAGES] == []
