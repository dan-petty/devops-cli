"""`devops roadmap stage`: refuse a spec scenario that names code with no behavior test (#3321)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.stage.stage_change import (
    StageGroup,
    StageScenario,
    StageSpec,
    check_proposal,
)
from devops_cli.roadmap.stage.stage_paths import StagedTree
from tests.support.builders import make_stage_proposal

TREE = StagedTree(
    [
        "src/devops_cli/sample.py",
        "tests/test_sample.py",
    ]
)


def _spec_with(scenarios: list[StageScenario]) -> StageSpec:
    return StageSpec.model_validate(
        {
            "capability": "comment-thread",
            "purpose": "Defines how the job reads comments, so none is lost.",
            "added": [
                {
                    "name": "The job keeps every comment",
                    "text": "The job SHALL keep every comment of a thread.",
                    "scenarios": [s.model_dump() for s in scenarios],
                }
            ],
        }
    )


def _group(test: str = "Write `test_x` in `tests/test_sample.py`") -> StageGroup:
    return StageGroup.model_construct(
        title="A behavior group",
        kind="behavior",
        reads=["src/devops_cli/sample.py"],
        changes=["src/devops_cli/sample.py"],
        creates=[],
        creates_lines={},
        test=test,
        implementation="Do x in `src/devops_cli/sample.py`",
        documentation=None,
        verify="uv run devops ci test tests/test_sample.py",
    )


def test_a_scenario_that_names_code_with_no_behavior_test_is_refused() -> None:
    scenario = StageScenario(
        name="The loki mode",
        when="single binary is configured",
        then="`_loki_mode` raises a failure",
    )
    spec = _spec_with([scenario])
    proposal = make_stage_proposal(specs=[spec], groups=[_group()])

    problems = check_proposal(proposal, ["comment-thread"], TREE, registry=())

    matching = [p for p in problems if "The loki mode" in p and "_loki_mode" in p]
    assert len(matching) == 1


def test_a_scenario_that_names_a_command_has_no_scenario_problem() -> None:
    scenario = StageScenario(
        name="The loki mode",
        when="single binary is configured",
        then="`_loki_mode` runs `helm template`",
    )
    spec = _spec_with([scenario])
    proposal = make_stage_proposal(specs=[spec], groups=[_group()])

    problems = check_proposal(proposal, ["comment-thread"], TREE, registry=())

    assert not any("The loki mode" in p or "_loki_mode" in p for p in problems)


def test_a_behavior_group_that_names_the_code_in_test_has_no_scenario_problem() -> None:
    scenario = StageScenario(
        name="The loki mode",
        when="single binary is configured",
        then="`_loki_mode` raises a failure",
    )
    spec = _spec_with([scenario])
    group = _group(test="Write `test_loki` testing `_loki_mode` in `tests/test_sample.py`")
    proposal = make_stage_proposal(specs=[spec], groups=[group])

    problems = check_proposal(proposal, ["comment-thread"], TREE, registry=())

    assert not any("The loki mode" in p or "_loki_mode" in p for p in problems)


# ── A data file in the `when` of a scenario (#4316) ───────────────────────────

DATA_FILE = ".github/labels.yml"
DATA_TREE = StagedTree(["src/devops_cli/sample.py", "tests/test_sample.py", DATA_FILE])
FIXTURE_WHEN = (
    "the title of the issue is `fix(floor): the job drops a comment` and "
    f"`{DATA_FILE}` declares no `scope/floor`"
)


def _scenario_problems_of(
    when: str, then: str, group: StageGroup | None = None, tree: StagedTree = DATA_TREE
) -> list[str]:
    scenario = StageScenario(name="A scope that no label declares", when=when, then=then)
    proposal = make_stage_proposal(specs=[_spec_with([scenario])], groups=[group or _group()])
    return [
        p
        for p in check_proposal(proposal, ["comment-thread"], tree, registry=())
        if "no behavior" in p
    ]


def test_a_data_file_in_the_when_that_no_group_touches_needs_no_test_text() -> None:
    problems = _scenario_problems_of(FIXTURE_WHEN, "the job refuses the title")

    assert problems == []


def test_a_data_file_in_the_when_with_a_code_name_in_the_then_needs_the_code_tested() -> None:
    problems = _scenario_problems_of(FIXTURE_WHEN, "`_scope_check` raises a failure")

    assert len(problems) == 1
    assert "_scope_check" in problems[0]


def test_a_path_in_the_then_is_judged_also_when_it_is_a_data_file() -> None:
    problems = _scenario_problems_of("a scope is checked", f"the job reads `{DATA_FILE}`")

    assert len(problems) == 1
    assert DATA_FILE in problems[0]


def test_a_path_in_the_then_that_no_test_names_is_refused() -> None:
    problems = _scenario_problems_of("the job runs", "`src/devops_cli/sample.py` holds the fix")

    assert len(problems) == 1
    assert "src/devops_cli/sample.py" in problems[0]


def test_a_path_in_the_when_that_a_behavior_group_changes_needs_a_test_that_names_it() -> None:
    problems = _scenario_problems_of(
        "`src/devops_cli/sample.py` holds a bad line", "the job refuses the plan"
    )

    assert len(problems) == 1
    assert "src/devops_cli/sample.py" in problems[0]


def test_a_path_in_the_when_that_a_behavior_group_reads_needs_a_test_that_names_it() -> None:
    group = _group()
    group.reads = [DATA_FILE]

    problems = _scenario_problems_of(FIXTURE_WHEN, "the job refuses the title", group)

    assert len(problems) == 1
    assert DATA_FILE in problems[0]


def test_a_path_in_the_when_that_the_test_names_passes() -> None:
    group = _group(test=f"Write `test_x` in `tests/test_sample.py` for `{DATA_FILE}`")
    group.reads = [DATA_FILE]

    assert _scenario_problems_of(FIXTURE_WHEN, "the job refuses the title", group) == []


# ── A scenario that names no code needs a behavior task (#3423) ──────────────

FIELD_SCENARIO = StageScenario(
    name="A What Changes line below the least length",
    when="a plan holds a What Changes line",
    then="the check refuses the line",
)
FIELD_SPEC = _spec_with([FIELD_SCENARIO])


def _field_problems(base: dict[str, tuple[str, ...]] | None, group: StageGroup) -> list[str]:
    proposal = make_stage_proposal(specs=[FIELD_SPEC], groups=[group])
    return [
        problem
        for problem in check_proposal(
            proposal, ["comment-thread"], TREE, base_scenarios=base, registry=()
        )
        if "A What Changes line below the least length" in problem
    ]


def test_a_scenario_that_names_only_a_field_with_no_covering_task_is_refused() -> None:
    problems = _field_problems({"comment-thread": ()}, _group(test="Write `test_x`"))

    assert len(problems) == 1
    assert "The job keeps every comment" in problems[0]


def test_a_task_that_names_the_scenario_covers_it() -> None:
    group = _group(test="Write a test for A What Changes line below the least length")

    assert _field_problems({"comment-thread": ()}, group) == []


def test_a_verify_that_runs_the_changed_test_module_covers_the_scenario() -> None:
    group = StageGroup.model_construct(
        title="A behavior group",
        kind="behavior",
        reads=[],
        changes=["src/devops_cli/sample.py", "tests/test_sample.py"],
        creates=[],
        creates_lines={},
        test="Write `test_x`",
        implementation="Do x in `src/devops_cli/sample.py`",
        documentation=None,
        verify="uv run devops ci test tests/test_sample.py",
    )

    assert _field_problems({"comment-thread": ()}, group) == []


def test_a_scenario_of_the_base_spec_needs_no_new_task() -> None:
    base = {"comment-thread": ("A What Changes line below the least length",)}

    assert _field_problems(base, _group(test="Write `test_x`")) == []


# ── A changed manifest, workflow or config file needs a command proof (#6080) ──

MANIFEST = "k8s/devops/cronjob-runner.yaml"
CONFIG_SCENARIO = "The runner mounts the cache"
CONFIG_TREE = StagedTree(
    [
        "src/devops_cli/sample.py",
        "tests/test_sample.py",
        "docs/TESTING.md",
        "pyproject.toml",
        ".github/workflows/ci.yml",
        MANIFEST,
    ]
)


def _other_group(path: str) -> StageGroup:
    return StageGroup.model_construct(
        title="Change the file",
        kind="other",
        reads=[],
        changes=[path],
        creates=[],
        creates_lines={},
        test=None,
        implementation=f"Change `{path}`",
        documentation=None,
        verify="uv run devops ci --check --only k8s",
    )


def _config_problems(
    then: str,
    *groups: StageGroup,
    path: str = MANIFEST,
    base: dict[str, tuple[str, ...]] | None = None,
) -> list[str]:
    scenario = StageScenario(name=CONFIG_SCENARIO, when=f"`{path}` is applied", then=then)
    proposal = make_stage_proposal(
        specs=[_spec_with([scenario])], groups=[_other_group(path), *groups]
    )
    return [
        problem
        for problem in check_proposal(
            proposal, ["comment-thread"], CONFIG_TREE, base_scenarios=base, registry=()
        )
        if CONFIG_SCENARIO in problem
    ]


@pytest.mark.parametrize("path", [MANIFEST, ".github/workflows/ci.yml", "pyproject.toml"])
def test_a_scenario_of_a_changed_config_file_with_no_command_is_refused(path: str) -> None:
    (problem,) = _config_problems("the runner Job mounts the cache volume", path=path)

    assert f"`{path}`" in problem
    assert "validator command or the live check" in problem


def test_a_behavior_test_that_names_the_changed_manifest_is_no_proof() -> None:
    reader = _group(test=f"Write `test_x` in `tests/test_sample.py` that reads `{MANIFEST}`")

    (problem,) = _config_problems("the runner Job mounts the cache volume", reader)

    assert f"`{MANIFEST}`" in problem


@pytest.mark.parametrize(
    "command",
    [
        "uv run devops ci --check --only k8s",
        "uv run devops k8s validate k8s/devops",
        "uv run devops k8s searxng-check",
        "kubectl get cronjob runner",
    ],
)
def test_a_validator_command_or_a_live_check_proves_a_changed_manifest(command: str) -> None:
    assert _config_problems(f"`{command}` shows the cache volume of the runner Job") == []


@pytest.mark.parametrize(
    "command", ["uv run devops ci test tests/test_sample.py", "uv run pytest tests/test_sample.py"]
)
def test_a_test_run_is_no_proof_of_a_changed_manifest(command: str) -> None:
    (problem,) = _config_problems(f"`{command}` passes")

    assert f"`{MANIFEST}`" in problem


def test_a_scenario_of_the_base_spec_that_names_a_changed_manifest_is_exempt() -> None:
    base = {"comment-thread": (CONFIG_SCENARIO,)}

    assert _config_problems("the runner Job mounts the cache volume", base=base) == []


def test_a_changed_document_keeps_the_rule_of_a_file_that_a_test_names() -> None:
    """A Markdown document is no config file: a scenario that names it keeps the code rule."""
    problems = _config_problems("`docs/TESTING.md` states the rule", path="docs/TESTING.md")

    assert len(problems) == 1
    assert "validator command" not in problems[0]


def _shell_problems(*scenarios: StageScenario) -> list[str]:
    """Run `check_proposal` on `zsh/aliases.zsh` with one or more scenarios."""
    path = "zsh/aliases.zsh"
    tree = StagedTree([path])
    proposal = make_stage_proposal(specs=[_spec_with(list(scenarios))], groups=[_other_group(path)])
    return check_proposal(
        proposal, ["comment-thread"], tree, base_scenarios={"comment-thread": ()}, registry=()
    )


@pytest.mark.parametrize(
    "command",
    [
        "zsh -i -c 'alias ll'",
        "bash -lc 'alias ll'",
        "sh -c 'alias ll'",
        "git grep -n alias aliases.zsh",
    ],
)
def test_a_shell_command_or_git_grep_proves_a_changed_shell_file(command: str) -> None:
    scenario = StageScenario(
        name="Live shell alias check",
        when="`zsh/aliases.zsh` is sourced",
        then=f"`{command}` exits 0",
    )
    assert _shell_problems(scenario) == []


@pytest.mark.parametrize("word", ["zsh", "bash", "sh"])
def test_a_lone_shell_word_proves_nothing(word: str) -> None:
    scenario = StageScenario(
        name="Bare shell word",
        when="`zsh/aliases.zsh` is sourced",
        then=f"`{word}` exits 0",
    )
    (problem,) = _shell_problems(scenario)
    assert (
        "Bare shell word" in problem,
        "`zsh/aliases.zsh`" in problem,
        "validator command" in problem,
    ) == (
        True,
        True,
        True,
    )


def test_two_scenarios_with_live_shell_checks_pass() -> None:
    first = StageScenario(
        name="Zsh alias check",
        when="`zsh/aliases.zsh` is sourced in zsh",
        then="`zsh -i -c 'alias ll'` prints the alias",
    )
    second = StageScenario(
        name="Bash alias check",
        when="`zsh/aliases.zsh` is sourced in bash",
        then="`bash -lc 'alias ll'` prints the alias",
    )
    assert _shell_problems(first, second) == []
