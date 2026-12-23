"""The table of the tools that the runner image must hold (#3072).

The first tests read the sources of the checks offline: the `make` targets, the hooks of
`.pre-commit-config.yaml`, the required jobs of `ci.yml` and the live-marked tests. They fail when a
program that one of them needs is in neither `RUNNER_TOOLS` nor `NOT_IN_RUNNER`. A test reads the
`require_binary` calls of the roadmap steps and fails when a step needs a program that is not a
tool of the image (#8889). The last tests run the check of a tool over the process fake. No test
compares a tool version with the `Dockerfile`: the devtools image gives the version of each tool
(#5585, #4361).
"""

from __future__ import annotations

import ast
import importlib.metadata
import re
import shlex
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml

from devops_cli.core.binaries import require_binary
from devops_cli.roadmap import steps
from devops_cli.roadmap.runner_tools import (
    IMAGE_TOOLS,
    NOT_IN_RUNNER,
    RUNNER_TOOLS,
    RunnerTool,
    ToolSource,
    expected_text,
    failures,
    main,
    tool_failure,
    tool_names,
)
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.paths import REPO_ROOT, TESTS_ROOT
from tests.support.trees import parse_python_file

HELD = set(tool_names())
DECIDED = HELD | set(NOT_IN_RUNNER)


def _text(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def _programs(argv: Sequence[str]) -> list[str]:
    """The programs that one command of a row starts: its first word, the tool that `uv run`
    starts, and `nice`, which a row can put in front of that tool."""
    words = list(argv)
    found = [words[0]]
    if words[:2] == ["uv", "run"]:
        rest = words[2:]
        while rest and rest[0].startswith("-"):
            rest = rest[1:]
        if rest and rest[0] == "nice":
            found.append("nice")
            rest = rest[3:]
        if rest:
            found.append(rest[0])
    return found


def _make_targets() -> set[str]:
    """The targets of the `Makefile`."""
    return set(re.findall(r"^([A-Za-z][\w-]*):", _text("Makefile"), flags=re.MULTILINE))


def _hooks() -> dict[str, dict[str, Any]]:
    config = yaml.safe_load(_text(".pre-commit-config.yaml"))
    return {hook["id"]: hook for repo in config["repos"] for hook in repo["hooks"]}


def _hook_programs() -> dict[str, set[str]]:
    """The programs of the hooks. A hook of a remote repository runs under `pre-commit`; a local
    hook runs its `entry` unless its `language` is built into `pre-commit`."""
    config = yaml.safe_load(_text(".pre-commit-config.yaml"))
    found: dict[str, set[str]] = {}
    for repo in config["repos"]:
        for hook in repo["hooks"]:
            if repo["repo"] == "local" and hook.get("language") not in {"pygrep", "fail"}:
                found[hook["id"]] = set(_programs(shlex.split(hook["entry"])))
            else:
                found[hook["id"]] = {"pre-commit"}
    return found


def _gate_job_tools() -> dict[str, set[str]]:
    """The tools that the required jobs `static` and `test-shard` of `ci.yml` install or take from
    the devtools image (#6416), by job."""
    jobs = yaml.safe_load(_text(".github/workflows/ci.yml"))["jobs"]
    found: dict[str, set[str]] = {}
    # The gate `test` installs its tools in the shard jobs `test-shard` (#3050).
    for name, job in (("static", "static"), ("test", "test-shard")):
        tools: set[str] = set()
        for step in jobs[job]["steps"]:
            if "actionlint" in step.get("uses", ""):
                tools.add("actionlint")
            if step.get("uses") == "$/.github/actions/devtools-commands":
                tools.update(str(step["with"]["commands"]).split())
            words = shlex.split(step.get("run", "").replace("\n", " "))
            tools.update(words[index + 1] for index, word in enumerate(words) if word == "--tool")
        found[name] = tools
    return found


def _live_marks() -> Iterator[tuple[Path, str]]:
    """The test module and the binary of each `@pytest.mark.live(...)` argument in the tests, read
    from the syntax tree."""
    for path in TESTS_ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "mark.live(" not in source or path.name == "test_hermetic_floor.py":
            continue
        for node in ast.walk(parse_python_file(path)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "live"
            ):
                yield from (
                    (path, arg.value)
                    for arg in node.args
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                )


def _live_binaries() -> Iterator[str]:
    """The binaries named by `@pytest.mark.live(...)` in the tests."""
    for _, binary in _live_marks():
        yield binary


# ── The sources of the gate need no program outside the two tables ──────────────────────────


def test_each_program_of_a_hook_is_held_or_left_out_with_a_reason() -> None:
    needed = set().union(*_hook_programs().values())

    assert sorted(needed - DECIDED) == []


def test_each_binary_of_a_live_marked_test_is_held_or_left_out_with_a_reason() -> None:
    needed = set(_live_binaries())

    assert (sorted(needed - DECIDED), "jq" in needed) == ([], True)


def test_the_google_chrome_reason_names_each_test_module_that_marks_it_live() -> None:
    """A host with no Chrome skips the live browser tests, so the reason of `google-chrome` names
    each module that runs them in the job `Browser` (#7616)."""
    modules = {
        path.relative_to(REPO_ROOT).as_posix()
        for path, binary in _live_marks()
        if binary == "google-chrome"
    }
    reason = NOT_IN_RUNNER["google-chrome"]

    assert {
        "tests/design/test_report_layout.py",
        "tests/roadmap/project_review/test_review_page_browser.py",
    } <= modules
    assert sorted(module for module in modules if module not in reason) == []


def _step_required_programs() -> dict[str, set[str]]:
    """The program of each `require_binary` call in the modules of the roadmap steps, with the
    file and line of each call. A first argument that is not a string literal stays in the result
    as its source text, so the test cannot pass on a call that it cannot read."""
    found: dict[str, set[str]] = {}
    for path in sorted(Path(steps.__file__).parent.rglob("*.py")):
        for node in ast.walk(parse_python_file(path)):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            called = (
                func.id
                if isinstance(func, ast.Name)
                else func.attr
                if isinstance(func, ast.Attribute)
                else ""
            )
            if called != require_binary.__name__:
                continue
            first = node.args[0] if node.args else None
            program = (
                first.value
                if isinstance(first, ast.Constant) and isinstance(first.value, str)
                else ast.unparse(first)
                if first is not None
                else "<no argument>"
            )
            found.setdefault(program, set()).add(f"{path.name}:{node.lineno}")
    return found


def test_each_program_that_a_step_requires_is_a_tool_of_the_image() -> None:
    """A step of a Service Job stops when `require_binary` finds no program on PATH. The smoke
    test of the runner image checks only the image tools of `RUNNER_TOOLS`. So a program that a
    step requires, and that the table does not hold as an image tool, fails only in the cluster:
    each docs-audit Job stopped on a program that the image did not hold (#8889)."""
    required = _step_required_programs()
    image = {tool.name for tool in IMAGE_TOOLS}

    assert (
        bool(required),
        {program: sorted(calls) for program, calls in required.items() if program not in image},
    ) == (True, {})


# ── The two tables agree with each other and with the sources ───────────────────────────────


def test_no_program_is_both_held_and_left_out() -> None:
    assert sorted(HELD & set(NOT_IN_RUNNER)) == []


def test_each_tool_is_listed_once_and_has_a_reason_to_be_there() -> None:
    names = tool_names()

    assert (len(names) == len(set(names)), [t.name for t in RUNNER_TOOLS if not t.needed_by]) == (
        True,
        [],
    )


def test_each_reason_to_hold_a_tool_names_a_real_target_hook_or_job() -> None:
    hooks, jobs = _hooks(), _gate_job_tools()
    known = {
        "make": _make_targets(),
        "hook": set(hooks),
        "gate": set(jobs),
    }
    unknown = []
    for tool in RUNNER_TOOLS:
        for reason in tool.needed_by:
            kind, _, name = reason.partition(":")
            if kind in known and name not in known[kind]:
                unknown.append(f"{tool.name}: {reason}")
            if kind not in {*known, "test", "job"}:
                unknown.append(f"{tool.name}: {reason}")

    assert unknown == []


# ── The check of one tool ───────────────────────────────────────────────────────────────────

PROJECT = importlib.metadata.version("devops-cli")
DEVOPS = next(tool for tool in RUNNER_TOOLS if tool.name == "devops")
UV = next(tool for tool in RUNNER_TOOLS if tool.name == "uv")


def _argv(call: ProcessCall) -> tuple[str, ...]:
    """The words of a call."""
    return call.argv


def test_the_project_passes_when_it_prints_its_installed_version(
    process_fake: ProcessFake,
) -> None:
    process_fake.answer("devops --version", ProcessAnswer(stdout=f"devops {PROJECT}\n"))

    assert tool_failure(DEVOPS) is None


def test_the_project_fails_when_it_prints_another_version(process_fake: ProcessFake) -> None:
    process_fake.answer("devops --version", ProcessAnswer(stdout="devops 0.0.1\n"))

    assert tool_failure(DEVOPS) == (
        f"Runner tool 'devops' is not at its installed version '{PROJECT}'. "
        "Its version command printed: devops 0.0.1"
    )


def test_a_tool_fails_when_its_version_command_fails(process_fake: ProcessFake) -> None:
    process_fake.answer(
        lambda call: _argv(call) == ("uv", "--version"), ProcessAnswer(returncode=127)
    )

    assert tool_failure(UV) == "Runner tool 'uv': `uv --version` exited with status 127."


def test_a_tool_with_no_command_fails_when_it_is_not_on_path(
    process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", lambda _name, path=None: None)

    assert tool_failure(RunnerTool("nice", ToolSource.BASE, ("hook:bandit-src",))) == (
        "Runner tool 'nice' is not on PATH."
    )


def test_a_tool_of_the_devtools_image_passes_on_any_version_and_runs_only_its_version_command(
    process_fake: ProcessFake,
) -> None:
    """The devtools image gives the version of these tools, and the `Dockerfile` pins that image
    by digest, so the check compares no version: the tool runs (#5585, #4361)."""
    process_fake.answer(lambda call: True, ProcessAnswer(stdout="tool 0.0.0\n"))
    pinned = [tool for tool in RUNNER_TOOLS if tool.source is ToolSource.DEVTOOLS]

    assert {tool.name: tool_failure(tool) for tool in pinned} == {
        tool.name: None for tool in pinned
    }
    assert [call.argv[0] for call in process_fake.calls] == [tool.check[0] for tool in pinned]


@pytest.fixture
def every_tool_passes(process_fake: ProcessFake) -> ProcessFake:
    """Each version command exits 0, and the project prints its installed version."""

    def answer(call: Any) -> ProcessAnswer:
        tool = next(t for t in RUNNER_TOOLS if t.check and t.check[0] == call.argv[0])
        return ProcessAnswer(stdout=f"{tool.name} {expected_text(tool)}\n")

    process_fake.answer(lambda call: True, answer)
    return process_fake


def test_every_tool_of_the_image_has_a_check_that_the_fake_can_answer(
    every_tool_passes: ProcessFake,
) -> None:
    """This fails when an installed version cannot be read, such as a project that is not
    installed."""
    assert failures(IMAGE_TOOLS) == []


def test_main_prints_each_failure_and_exits_1(
    process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    process_fake.answer(lambda call: call.argv[0] == "uv", ProcessAnswer(returncode=127))

    assert main() == 1
    assert "Runner tool 'uv': `uv --version` exited with status 127." in capsys.readouterr().err


def test_main_checks_the_tools_of_the_image_and_no_tool_of_the_checkout(
    every_tool_passes: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """The image holds no dev dependency (#6517): pytest, ruff and mypy come from what the setup
    commands of a checkout build, so the check of the image runs none of them. It runs the
    `pre-commit` of the image, which installs the git hooks of a checkout (#7926, #8040)."""
    assert main() == 0
    assert f"All {len(IMAGE_TOOLS)} runner tools are on PATH and run." in capsys.readouterr().out
    started = {call.argv[0] for call in every_tool_passes.calls}
    assert started & {"pytest", "ruff", "mypy", "pre-commit"} == {"pre-commit"}


# ── The review scanners run in the pod of a runner Job (#3827) ──────────────────────────────

REVIEW_SCANNERS = ("gitleaks", "pluto", "osv-scanner", "golangci-lint", "semgrep")


def test_the_review_scanners_are_runner_tools_from_the_devtools_image() -> None:
    """The direct executor runs each scanner of the review in the pod, so the runner holds the five
    that the devtools image installs, and the runner holds the binary of each analyzer of the
    review. No scanner is in `NOT_IN_RUNNER`."""
    from devops_cli.ai.review.pipeline import STATIC_ANALYZERS

    held = {tool.name: tool for tool in RUNNER_TOOLS}
    analyzers = {binary for _, binary, _ in STATIC_ANALYZERS}

    assert (
        [name for name in REVIEW_SCANNERS if name not in held],
        sorted(
            name
            for name in REVIEW_SCANNERS
            if name in held and held[name].source is not ToolSource.DEVTOOLS
        ),
        sorted(set(REVIEW_SCANNERS) & set(NOT_IN_RUNNER)),
        sorted(analyzers - HELD),
    ) == ([], [], [], [])


def test_ansible_runner_in_runner_tools() -> None:
    runner_tool = next((t for t in RUNNER_TOOLS if t.name == "ansible-runner"), None)
    assert runner_tool is not None
    assert any(reason.startswith("job:") for reason in runner_tool.needed_by)


def test_gitleaks_is_needed_by_hook_and_static_gate() -> None:
    """`gitleaks` in `RUNNER_TOOLS` backs both the `gitleaks` commit hook and `gate:static` (#7221)."""
    gitleaks_tool = next(tool for tool in RUNNER_TOOLS if tool.name == "gitleaks")
    assert {"job", "gate:static", "hook:gitleaks"} <= set(gitleaks_tool.needed_by)


def test_kilo_is_registered_for_stage_job_and_absent_from_not_in_runner() -> None:
    """`RUNNER_TOOLS` holds `kilo` from devtools for `job:stage`, and `NOT_IN_RUNNER` excludes it (#7269)."""
    kilo_tool = next((tool for tool in RUNNER_TOOLS if tool.name == "kilo"), None)
    assert kilo_tool is not None
    assert (kilo_tool.source, kilo_tool.check, kilo_tool.needed_by) == (
        ToolSource.DEVTOOLS,
        ("kilo", "--version"),
        ("job:stage",),
    )
    assert "kilo" not in NOT_IN_RUNNER
