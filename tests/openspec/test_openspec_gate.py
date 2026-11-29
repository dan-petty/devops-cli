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

from devops_cli.config.constants import CONST_OPENSPEC_SCAFFOLD_MARKER, CONST_OPENSPEC_WORKFLOWS
from devops_cli.exceptions import DependencyError
from devops_cli.lang import MESSAGES
from devops_cli.openspec import gate
from devops_cli.openspec.gate import GateCheck, GateFinding, check_openspec
from devops_cli.roadmap.stage import stage_change
from tests.support.fakes.openspec import OpenSpecFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import REPO_ROOT

Cli = Callable[..., Any]

INSTALL_COMMAND = "npm ci --ignore-scripts"
# The key of OpenSpec in the `packages` of a `package-lock.json`.
LOCKED_PACKAGE = "node_modules/@fission-ai/openspec"
# A release of OpenSpec other than the one the lockfile pins.
OLDER_VERSION = "1.14.3"
# The commands the gate runs over a tree with no change and no spec, in order: the isolated
# configuration, the version of the command on PATH, the change list, the two validations, the
# regeneration of the skills, the probe change and the instructions of each artifact.
EMPTY_TREE_COMMANDS = [
    ("config", "set", "telemetry.enabled", "false"),
    ("config", "set", "profile", "custom"),
    ("config", "set", "workflows", '["propose", "explore", "apply", "update"]'),
    ("--version",),
    ("list", "--json"),
    ("validate", "--all", "--strict"),
    ("validate", "--archived"),
    ("update", "--force"),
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


def _locked_version() -> str:
    """The version of OpenSpec that the `package-lock.json` of the repository pins."""
    lock = json.loads((REPO_ROOT / "package-lock.json").read_text(encoding="utf-8"))
    return str(lock["packages"][LOCKED_PACKAGE]["version"])


def _pin_in_lockfile(tree: Path, version: str) -> None:
    """Make the `package-lock.json` of `tree` pin OpenSpec at `version`."""
    lockfile = tree / "package-lock.json"
    lock = json.loads(lockfile.read_text(encoding="utf-8"))
    lock["packages"][LOCKED_PACKAGE]["version"] = version
    lockfile.write_text(json.dumps(lock), encoding="utf-8")


def _npm_installed_openspec(tree: Path) -> Path:
    """The `openspec` that `npm ci --ignore-scripts` links into `node_modules/.bin` of `tree`."""
    program = tree / "node_modules" / ".bin" / "openspec"
    program.parent.mkdir(parents=True)
    program.write_text("#!/usr/bin/env node\n", encoding="utf-8")
    return program


def test_the_gate_names_the_version_the_binary_prints(openspec_fake: OpenSpecFake) -> None:
    """A binary other than the lock's writes other skill text, so the gate reports the version it
    prints and runs no other check: the advice to regenerate would write that text back."""
    tree = openspec_fake.tree("empty")
    openspec_fake.version = OLDER_VERSION
    skill = tree / ".claude/skills/openspec-explore/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "A hand edit.\n", encoding="utf-8")

    [finding] = check_openspec(tree)

    assert (
        finding.check,
        OLDER_VERSION in finding.detail,
        _locked_version() in finding.detail,
        INSTALL_COMMAND in finding.detail,
        str(openspec_fake.bin_dir / "openspec") in finding.detail,
        "regenerate" in finding.detail,
        [call.argv for call in openspec_fake.calls if call.argv[0] == "update"],
    ) == (GateCheck.VERSION, True, True, True, True, False, [])


def test_the_locked_binary_keeps_the_skill_finding(openspec_fake: OpenSpecFake) -> None:
    """The command at the lock's version judges the skills, so an edited skill is the finding and
    the advice to regenerate it still holds."""
    tree = openspec_fake.tree("empty")
    openspec_fake.version = _locked_version()
    skill = tree / ".claude/skills/openspec-explore/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "A hand edit.\n", encoding="utf-8")

    findings = check_openspec(tree)

    assert [(finding.check, RUN_REGENERATE in finding.detail) for finding in findings] == [
        (GateCheck.SKILLS, True)
    ]


def test_the_gate_reports_a_binary_that_prints_no_version(openspec_fake: OpenSpecFake) -> None:
    """A binary that cannot state its version cannot be shown to be the lock's, so the gate fails
    with the unreadable detail instead of judging the skills or reporting a mismatch with None."""
    tree = openspec_fake.tree("empty")
    openspec_fake.script(("--version",), 1)

    [finding] = check_openspec(tree)

    expected = MESSAGES.openspec.version_unreadable.format(
        path=openspec_fake.bin_dir / "openspec",
        locked=_locked_version(),
        hint=MESSAGES.openspec.missing_hint,
    )
    assert finding == GateFinding(GateCheck.VERSION, expected)


@pytest.mark.parametrize("stdout", ["1.17.0\n", f"{OLDER_VERSION}\n", "locked"])
def test_the_gate_treats_a_nonzero_version_exit_with_output_as_unreadable(
    openspec_fake: OpenSpecFake, stdout: str
) -> None:
    """A nonzero exit of `openspec --version` gives no trustworthy version even when stdout holds
    a version string, so the gate reports the unreadable finding instead of passing or mismatching."""
    tree = openspec_fake.tree("empty")
    locked = _locked_version()
    version_stdout = f"{locked}\n" if stdout == "locked" else stdout
    openspec_fake.script(("--version",), 1, stdout=version_stdout, stderr="boom\n")

    [finding] = check_openspec(tree)

    expected = MESSAGES.openspec.version_unreadable.format(
        path=openspec_fake.bin_dir / "openspec",
        locked=locked,
        hint=MESSAGES.openspec.missing_hint,
    )
    assert finding == GateFinding(GateCheck.VERSION, expected)


def test_the_gate_compares_with_the_lockfile_of_the_checkout(openspec_fake: OpenSpecFake) -> None:
    """The `package-lock.json` of the checkout is the pin, so a binary at the version of an older
    pin fails when the lockfile moves, and the finding names both versions."""
    tree = openspec_fake.tree("empty")
    openspec_fake.version = _locked_version()
    _pin_in_lockfile(tree, "9.9.9")

    [finding] = check_openspec(tree)

    assert (
        finding.check,
        _locked_version() in finding.detail,
        "9.9.9" in finding.detail,
        "package-lock.json" in finding.detail,
        INSTALL_COMMAND in finding.detail,
        [call.argv for call in openspec_fake.calls if call.argv[0] == "update"],
    ) == (GateCheck.VERSION, True, True, True, True, [])


def test_a_checkout_whose_lockfile_pins_no_openspec_fails_the_version_check(
    openspec_fake: OpenSpecFake,
) -> None:
    """With no `package-lock.json`, nothing says which OpenSpec writes the skills, so the gate
    names the lockfile and the package and runs no other check."""
    tree = openspec_fake.tree("empty")
    (tree / "package-lock.json").unlink()

    [finding] = check_openspec(tree)

    assert (
        finding.check,
        "package-lock.json" in finding.detail,
        "@fission-ai/openspec" in finding.detail,
        [call.argv for call in openspec_fake.calls if call.argv[0] == "update"],
    ) == (GateCheck.VERSION, True, True, [])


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


def test_a_version_finding_names_the_openspec_that_npm_installed(
    openspec_fake: OpenSpecFake,
) -> None:
    """The version finding names the path of the binary that the gate ran."""
    tree = openspec_fake.tree("empty")
    program = _npm_installed_openspec(tree)
    openspec_fake.version = OLDER_VERSION

    [finding] = check_openspec(tree)

    assert (
        finding.check,
        str(program) in finding.detail,
        str(openspec_fake.bin_dir / "openspec") in finding.detail,
    ) == (GateCheck.VERSION, True, False)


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


RUN_REGENERATE = "run `uv run devops openspec regenerate` and commit the result."


def test_a_hand_edited_skill_fails_the_gate(openspec_fake: OpenSpecFake) -> None:
    """The skills are generated, so a regeneration under the isolated profile must leave the
    tree as it is."""
    tree = openspec_fake.tree("empty")
    skill = tree / ".claude/skills/openspec-explore/SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "A hand edit.\n", encoding="utf-8")

    assert check_openspec(tree) == [
        GateFinding(
            GateCheck.SKILLS,
            ".claude/skills/openspec-explore/SKILL.md is not what `openspec update` writes "
            f"under the isolated custom profile: {RUN_REGENERATE}",
        )
    ]


def test_skills_of_a_wider_profile_fail_the_gate(openspec_fake: OpenSpecFake) -> None:
    """A developer's global profile once added the archive skill, which writes the living spec
    that only the pull request that closes a change may: the regeneration removes it, and the
    tree still holds it."""
    tree = openspec_fake.tree("empty")
    _write_skill(tree, ".agents/skills/openspec-archive-change/SKILL.md", "Archive.\n")

    assert check_openspec(tree) == [
        GateFinding(
            GateCheck.SKILLS,
            ".agents/skills/openspec-archive-change/SKILL.md is not written by `openspec "
            "update` under the isolated custom profile: delete it, or "
            f"{RUN_REGENERATE}",
        )
    ]


def test_a_skill_the_regeneration_writes_and_the_tree_lacks_fails_the_gate(
    openspec_fake: OpenSpecFake,
) -> None:
    """A skill deleted from the tree is a drift as well."""
    tree = openspec_fake.tree("empty")
    (tree / ".agents/skills/openspec-propose/SKILL.md").unlink()

    assert check_openspec(tree) == [
        GateFinding(
            GateCheck.SKILLS,
            ".agents/skills/openspec-propose/SKILL.md is what `openspec update` writes under the "
            f"isolated custom profile and is not in the tree: {RUN_REGENERATE}",
        )
    ]


CLAUDE_SKILLS = ".claude/skills/openspec-*/**/*"
AGENTS_SKILLS = ".agents/skills/openspec-*/**/*"
AGENTS_MARKER = ".agents/skills/.openspec-target"


@pytest.mark.parametrize(
    ("deleted", "patterns"),
    [
        ([".claude/skills/openspec-*"], [CLAUDE_SKILLS]),
        ([".claude"], [CLAUDE_SKILLS]),
        ([".agents"], [AGENTS_SKILLS, AGENTS_MARKER]),
        ([".claude", ".agents"], [CLAUDE_SKILLS, AGENTS_SKILLS, AGENTS_MARKER]),
    ],
    ids=["claude-skills", "claude-tree", "agents-tree", "both-trees"],
)
def test_a_deleted_skill_tree_fails_the_gate(
    openspec_fake: OpenSpecFake, deleted: list[str], patterns: list[str]
) -> None:
    """`openspec update` finds an agent by the skills it holds, so a tree deleted whole is not
    written back by a regeneration and the comparison alone cannot see it: the gate names each
    glob of the generated files that matches no file, and says to restore it from git."""
    tree = openspec_fake.tree("empty")
    for doomed in (path for pattern in deleted for path in tree.glob(pattern)):
        shutil.rmtree(doomed)

    assert check_openspec(tree) == [
        GateFinding(
            GateCheck.SKILLS,
            f"No file matches {pattern}. `openspec update` writes a skill tree only where one "
            "exists, so `uv run devops openspec regenerate` cannot write it back: restore it "
            "from git.",
        )
        for pattern in patterns
    ]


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


def test_a_tree_whose_claude_skills_link_to_the_shared_copy_passes_the_gate(
    openspec_fake: OpenSpecFake,
) -> None:
    """OpenSpec 2.x keeps one copy of each skill in `.agents/skills`, links each
    `.claude/skills/openspec-*` to its folder there, and keeps no copy in `.kilocode/skills`. The
    gate reads the files through each link, so the layout that `openspec update` writes passes."""
    tree = openspec_fake.tree("empty")
    linked = sorted((tree / ".claude/skills").glob("openspec-*"))
    for folder in linked:
        shutil.rmtree(folder)
        folder.symlink_to(Path("../../.agents/skills") / folder.name, target_is_directory=True)

    assert (check_openspec(tree), [folder.is_symlink() for folder in linked]) == (
        [],
        [True] * len(CONST_OPENSPEC_WORKFLOWS),
    )


def test_project_skills_pass_the_gate(openspec_fake: OpenSpecFake) -> None:
    """Extra project skills under .claude/skills and .agents/skills pass the gate."""
    tree = openspec_fake.tree("empty")
    _write_skill(
        tree,
        ".claude/skills/devops-openspec-new/SKILL.md",
        "---\nname: devops-openspec-new\ndescription: test\n---\nRun devops openspec new\n",
    )
    _write_skill(
        tree,
        ".agents/skills/devops-openspec-new/SKILL.md",
        "---\nname: devops-openspec-new\ndescription: test\n---\nRun devops openspec new\n",
    )

    findings = check_openspec(tree)
    assert findings == []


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
