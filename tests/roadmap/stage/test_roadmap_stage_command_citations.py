"""The devops commands, options and MCP exposure table keys cited in a plan (#3302)."""

from __future__ import annotations

import pytest

from devops_cli.roadmap.stage.stage_change import ProposalGate, check_gates, check_proposal
from devops_cli.roadmap.stage.stage_commands import command_citation_problems
from devops_cli.roadmap.stage.stage_paths import StagedTree
from tests.support.builders import make_stage_proposal

TREE = StagedTree(["src/devops_cli/sample.py"])
KNOWN = ["comment-thread"]


def test_unknown_subcommand_is_refused() -> None:
    plan = make_stage_proposal(feasibility=["The probe cites `uv run devops ai ast-graph --help`."])

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "ai ast-graph" in problems[0] or "ast-graph" in problems[0]


def test_known_subcommand_is_accepted() -> None:
    plan = make_stage_proposal(feasibility=["The probe cites `uv run devops ai ast graph --help`."])

    assert command_citation_problems(plan) == []


def test_unknown_option_is_refused() -> None:
    plan = make_stage_proposal(
        feasibility=["The probe cites `uv run devops gh pages verify --root_dir .`."]
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "--root_dir" in problems[0]


def test_known_option_is_accepted() -> None:
    plan = make_stage_proposal(
        feasibility=["The probe cites `uv run devops gh pages verify --dir .`."]
    )

    assert command_citation_problems(plan) == []


def test_unknown_mcp_exposure_key_is_refused() -> None:
    plan = make_stage_proposal(
        feasibility=['The plan cites the exposure table key ("ai", "ast-graph").']
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert '("ai", "ast-graph")' in problems[0]


def test_known_mcp_exposure_key_is_accepted() -> None:
    plan = make_stage_proposal(
        feasibility=['The plan cites the exposure table key ("ai", "ast", "graph").']
    )

    assert command_citation_problems(plan) == []


def test_a_quoted_tuple_of_another_table_is_no_mcp_key() -> None:
    # The live run of #4062 refused a tuple of the fixture table of `tests/conftest.py` (#4255).
    plan = make_stage_proposal(
        feasibility=['The fixture table in `tests/conftest.py` lists ("reset_logfire_bridge",).']
    )

    assert command_citation_problems(plan) == []


def test_the_sentence_of_the_tuple_decides_the_context() -> None:
    plan = make_stage_proposal(
        feasibility=['The exposure table has rows. The fixture lists ("ai", "ast-graph").']
    )

    assert command_citation_problems(plan) == []


def test_the_constant_name_gives_the_context() -> None:
    plan = make_stage_proposal(
        feasibility=['`CONST_MCP_EXPOSURE_TABLE` has no row ("ai", "ast-graph") today.']
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert '("ai", "ast-graph")' in problems[0]


def test_an_unknown_key_in_a_task_text_is_refused_with_the_context() -> None:
    group = make_stage_proposal().groups[0]
    update = {"implementation": 'Add the exposure table row ("ai", "ast-graph") to the table.'}
    plan = make_stage_proposal(groups=[group.model_copy(update=update)])

    assert len(command_citation_problems(plan)) == 1


def test_task_command_citation_is_checked() -> None:
    group = make_stage_proposal().groups[0]
    update = {"implementation": "Run `uv run devops gh pages verify --bad-opt` here"}
    plan = make_stage_proposal(groups=[group.model_copy(update=update)])

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "--bad-opt" in problems[0]


def test_placeholder_argument_is_accepted() -> None:
    plan = make_stage_proposal(feasibility=["Run `uv run devops openspec archive <change>`."])

    assert command_citation_problems(plan) == []


def test_the_prose_after_a_command_in_a_sentence_is_no_argument() -> None:
    # The sentence of the recorded plan 2152: the gate read "to confirm ..." as a subcommand of
    # `devops ci` (#4956).
    plan = make_stage_proposal(
        feasibility=[
            "First checks the implementation runs: uv run pytest tests/test_reference_extractor.py"
            " tests/test_builtin_tools.py -k 'numeric or ip' to confirm existing tests pass before"
            " and after the change; uv run devops ci to confirm the full gate including the"
            " constructs row passes."
        ]
    )

    assert command_citation_problems(plan) == []


def test_the_prose_after_a_command_with_no_arguments_is_no_argument() -> None:
    # The task text of the recorded plan 2524 (#4956).
    group = make_stage_proposal().groups[0]
    update = {
        "implementation": "In the handoff step, replace the uv run devops roadmap intake command"
        " with gh issue create."
    }
    plan = make_stage_proposal(groups=[group.model_copy(update=update)])

    assert command_citation_problems(plan) == []


def test_a_text_that_starts_with_a_command_ends_it_at_the_prose() -> None:
    group = make_stage_proposal().groups[0]
    update = {"implementation": "uv run devops ci and confirm exit code 0."}
    plan = make_stage_proposal(groups=[group.model_copy(update=update)])

    assert command_citation_problems(plan) == []


def test_each_command_of_a_sentence_is_checked_on_its_own() -> None:
    plan = make_stage_proposal(
        feasibility=[
            "(1) uv run devops ci test tests/test_sample.py to confirm the test fails; (2) uv run"
            " devops gh pages verify --root_dir docs to confirm the pages."
        ]
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "--root_dir" in problems[0]
    assert "uv run devops gh pages verify --root_dir`" in problems[0]


def test_an_unknown_option_in_prose_is_refused() -> None:
    plan = make_stage_proposal(
        feasibility=["Run uv run devops gh pages verify --root_dir docs to check the pages."]
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "--root_dir" in problems[0]


def test_an_unknown_subcommand_of_a_group_in_prose_is_refused() -> None:
    plan = make_stage_proposal(
        feasibility=["Run uv run devops roadmap bogus 3076 to see the job of the item."]
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "'bogus'" in problems[0]


@pytest.mark.parametrize(
    ("text", "token"),
    [
        # The spec scenario of #3302 and the defect of the recorded plan 2130, in a sentence.
        ("Run uv run devops ai ast-graph --help to see the options.", "'ast-graph'"),
        ("uv run devops ai ast-graph --help", "'ast-graph'"),
        ("Run uv run devops review scan --help to list the scanners.", "'scan'"),
        ("Run uv run devops ci fail-to-pas --base origin/main to prove it.", "'fail-to-pas'"),
    ],
)
def test_an_unknown_subcommand_before_an_option_in_prose_is_refused(text: str, token: str) -> None:
    # `devops ai`, `devops review` and `devops ci` run with no subcommand, but a sentence puts no
    # option after an English word, so the word before an option is a subcommand (#4956).
    plan = make_stage_proposal(feasibility=[text])

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert f"unknown command {token}" in problems[0]


@pytest.mark.parametrize(
    "text",
    [
        "Run uv run devops pr monitor 4982 --bogus to watch it.",
        "Run uv run devops pr monitor <pr_number> --bogus to watch it.",
        "Run uv run devops ci fail-to-pass --base origin/main --bogus to prove it.",
        "Run uv run devops ci test tests/a.py tests/b.py --bogus to confirm the test fails.",
        "Run uv run devops roadmap stage 4956 --bogus to stage it.",
    ],
)
def test_an_unknown_option_after_an_argument_or_a_value_in_prose_is_refused(text: str) -> None:
    # The command keeps its declared arguments, the values of its known options and a word before
    # an option, so the check still sees the option after them (#4956).
    plan = make_stage_proposal(feasibility=[text])

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "unknown option '--bogus'" in problems[0]


@pytest.mark.parametrize(
    "text",
    [
        "Run uv run devops ci fail-to-pass --base origin/main to prove it.",
        "Run uv run devops pr monitor <pr_number> until all checks pass.",
        "Run uv run devops ci --check --only lint,format to confirm the rows.",
        "Run uv run devops ci test tests/a.py -k 'numeric or ip' to confirm the test fails.",
        "Run uv run devops ci again -- it checks all the rows.",
    ],
)
def test_the_arguments_and_values_of_a_command_in_prose_are_accepted(text: str) -> None:
    plan = make_stage_proposal(feasibility=[text])

    assert command_citation_problems(plan) == []


def test_check_proposal_refuses_unknown_command_under_citation_gate() -> None:
    plan = make_stage_proposal(feasibility=["The probe cites `uv run devops ai ast-graph --help`."])

    found = check_gates(plan, KNOWN, TREE, registry=())

    assert any("ast-graph" in p for p in found[ProposalGate.CITATION])
    assert any("ast-graph" in p for p in check_proposal(plan, KNOWN, TREE, registry=()))


def test_plan_with_missing_required_option_is_refused() -> None:
    """The stage plan-check refuses a plan line that omits a required option (#4862)."""
    plan = make_stage_proposal(feasibility=["Run `devops pr describe 1` to print PR body."])

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "--summary" in problems[0]
    found = check_gates(plan, KNOWN, TREE, registry=())
    assert any("--summary" in p for p in found[ProposalGate.CITATION])
    assert any("--summary" in p for p in check_proposal(plan, KNOWN, TREE, registry=()))


_NAME = "devops pr describe has a JSON format"
_REQUIREMENT = {
    "name": _NAME,
    "text": "The command SHALL print JSON.",
    "scenarios": [{"name": "JSON", "when": "a person asks for JSON", "then": "it prints JSON"}],
}


@pytest.mark.parametrize(
    "delta",
    [
        {"added": [_REQUIREMENT]},
        {"modified": [_REQUIREMENT]},
        {"removed": [{"name": _NAME, "reason": "The form is gone."}]},
        {"renamed": [{"from_name": _NAME, "to_name": "The JSON form"}]},
        {"renamed": [{"from_name": "The JSON form", "to_name": _NAME}]},
    ],
    ids=["added", "modified", "removed", "renamed-from", "renamed-to"],
)
def test_a_span_that_names_a_requirement_of_the_delta_is_no_command(
    delta: dict[str, object],
) -> None:
    # A requirement name that starts with `devops` was read as a command line (#7927).
    group = make_stage_proposal().groups[0]
    update = {"test": f"For the requirement `{_NAME}`, write a test."}
    plan = make_stage_proposal(
        specs=[{"capability": "comment-thread", **delta}],
        groups=[group.model_copy(update=update)],
    )

    assert command_citation_problems(plan) == []


def test_a_span_that_names_a_base_requirement_is_no_command() -> None:
    name = "devops pr describe prints the title and the body"
    plan = make_stage_proposal(feasibility=[f"The base spec holds `{name}`."])
    requirements = {"pull-request-form": [name]}

    found = check_gates(plan, KNOWN, TREE, requirements=requirements, registry=())

    assert not [p for p in found[ProposalGate.CITATION] if "devops pr describe" in p]


@pytest.mark.parametrize(
    "command",
    [
        "devops pr describe has a YAML format",
        "devops pr describe has a JSON format --bogus",
        "uv run devops pr describe has a JSON format",
    ],
)
def test_a_command_span_that_is_no_requirement_name_is_refused(command: str) -> None:
    plan = make_stage_proposal(feasibility=[f"Run `{command}` to check it."])
    requirements = {"pull-request-form": ["devops pr describe has a JSON format"]}

    problems = command_citation_problems(plan, requirements)

    assert len(problems) == 1
    assert command in problems[0]


def test_a_requirement_name_does_not_hide_a_command_in_the_same_sentence() -> None:
    name = "devops pr describe has a JSON format"
    plan = make_stage_proposal(
        feasibility=[f"For `{name}`, run uv run devops roadmap bogus 3076 to see it."]
    )

    problems = command_citation_problems(plan, {"pull-request-form": [name]})

    assert len(problems) == 1
    assert "'bogus'" in problems[0]


@pytest.mark.parametrize(
    "line",
    [
        "`read_file` showed `docs/ENV_VARS.md:3:Generated by `uv run devops docs generate` from"
        " `src/x.py`. Do not edit.",
        "`read_file` showed `docs/x.md:3:Run `uv run devops gh pages verify --dir .` first.`",
        "`read_file` showed `docs/x.md:3:Run `uv run devops ci` and read the rows.`",
    ],
)
def test_a_command_in_a_quoted_source_line_ends_at_its_backtick(line: str) -> None:
    # The backticks of a quoted line break its pairs, so the command was read as prose, with
    # the closing backtick in its last word (#7927).
    plan = make_stage_proposal(feasibility=[line])

    assert command_citation_problems(plan) == []


def test_a_wrong_command_in_a_quoted_source_line_is_refused() -> None:
    plan = make_stage_proposal(
        feasibility=["`read_file` showed `docs/x.md:3:Run `uv run devops docs bogus` first.`"]
    )

    problems = command_citation_problems(plan)

    assert len(problems) == 1
    assert "'bogus'" in problems[0]
    assert "uv run devops docs bogus`:" in problems[0]


def test_plan_passes_content_problems() -> None:
    from devops_cli.roadmap.stage.stage_change import content_problems

    plan = make_stage_proposal()
    assert content_problems(plan) == []
