"""The proof commands of a proposal: a `devops` command and a `pre-commit run` command that a
criterion names must run in the repository of the item (#8932).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import UserPromptPart

from devops_cli.config.constants import (
    CONST_ROADMAP_REFINE_END_MARKER,
    CONST_ROADMAP_REFINE_RULES_SINCE,
    CONST_ROADMAP_REFINE_START_MARKER,
)
from devops_cli.roadmap.body_hash import body_hashes
from devops_cli.roadmap.refine.proof_commands import precommit_hook_stages, unrunnable_commands
from devops_cli.roadmap.refine.refine import (
    AcceptanceCriterion,
    JobCheck,
    QuestionAnswer,
    RefinementProposal,
    _refinable,
    form_check_details,
    form_checks,
    plan_refine,
)
from devops_cli.roadmap.stores.store import Item, RefineRecordKey
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.roadmap_refine import (
    REPO,
    ApprovingVerifier,
    MockLLMClient,
    require_item,
    seed_item,
    seed_new_items,
)
from tests.support.scripted_model import Script

_HOOKS = {"kube-linter": frozenset({"manual"}), "ruff": frozenset({"pre-commit"}), "any": None}


def _proposal(
    when: str, *, requirement: str = "The item SHALL pass its proof."
) -> RefinementProposal:
    """A whole proposal whose one criterion has the step `when`."""
    return RefinementProposal(
        existing_tool="No open tool covers the need.",
        problem_statement="The item needs a proof.",
        acceptance_criteria=[
            AcceptanceCriterion(
                name="A proof",
                requirement=requirement,
                scenario="The proof runs",
                when=when,
                then="the command exits 0",
            )
        ],
    )


def test_a_deleted_devops_command_in_a_code_span_fails_the_form_check() -> None:
    """The command `devops ci` is gone. The check names the part and the command, so the next
    request gives both to the model."""
    proposal = _proposal("`uv run devops ci --check --only docs` runs")

    assert (
        form_checks(proposal),
        [part.split(":")[0] for part in form_check_details(proposal)],
        "devops ci" in form_check_details(proposal)[0],
    ) == ([JobCheck.UNRUNNABLE_COMMAND], ["acceptance_criteria[0].when"], True)


def test_a_devops_command_that_resolves_passes_the_form_check() -> None:
    """The same proposal with a command of the tree has no failed check."""
    proposal = _proposal("`uv run devops docs check` runs")

    assert (form_checks(proposal), form_check_details(proposal)) == ([], ())


def test_a_deleted_command_in_plain_text_fails_the_form_check() -> None:
    """A command with no code span counts: its end is the first word that the tree does not take."""
    proposal = _proposal("uv run devops openspec check runs")

    assert form_checks(proposal) == [JobCheck.UNRUNNABLE_COMMAND]


@pytest.mark.parametrize(
    ("when", "requirement"),
    [
        ("`devops ci` runs", "The command `devops ci` SHALL exit with code 2 and a hint."),
        ("a page that names no `devops ci` is read", "The page SHALL hold no `devops ci`."),
        ("`devops brand new` (target) runs", "The item SHALL add a command."),
    ],
    ids=["named-by-the-requirement", "negated", "marked-target"],
)
def test_a_command_that_the_criterion_requires_or_rejects_passes(
    when: str, requirement: str
) -> None:
    """A criterion that adds a command, tests the rejection of a deleted one or says that a page
    names none is no proof that cannot run."""
    assert form_checks(_proposal(when, requirement=requirement)) == []


def test_a_command_that_another_criterion_requires_passes() -> None:
    """A change that adds a command names it in the requirement of one criterion and runs it in
    the steps of another, so the requirements of all criteria and the problem statement count."""
    proposal = _proposal("`devops brand new` runs")
    adds = proposal.acceptance_criteria[0].model_copy(
        update={"requirement": "The command `devops brand new` SHALL exist."}
    )
    uses = proposal.acceptance_criteria[0].model_copy(update={"name": "A use"})
    both = proposal.model_copy(
        update={
            "acceptance_criteria": [adds.model_copy(update={"when": "a person reads it"}), uses]
        }
    )

    assert form_checks(both) == []


@pytest.mark.parametrize(
    ("when", "fails"),
    [
        ("`uv run pre-commit run kube-linter --all-files` runs", True),
        ("`uv run pre-commit run kube-linter --all-files --hook-stage manual` runs", False),
        ("`uv run pre-commit run --hook-stage manual kube-linter --all-files` runs", False),
        ("`uv run pre-commit run ruff --all-files` runs", False),
        ("`uv run pre-commit run missing-hook --all-files` runs", True),
        ("`pre-commit run any` runs", False),
        ("`make lint && uv run pre-commit run kube-linter` runs", True),
    ],
    ids=[
        "manual-hook-with-no-stage",
        "stage-after-the-id",
        "stage-before-the-id",
        "hook-in-the-default-stage",
        "unknown-hook",
        "hook-of-any-stage",
        "chain",
    ],
)
def test_a_pre_commit_command_names_a_hook_that_runs_in_its_stage(when: str, fails: bool) -> None:
    """A hook of the stage `manual` runs only with `--hook-stage manual`, and a hook that the
    config does not hold cannot run. The option sits before or after the id."""
    expected = [JobCheck.UNRUNNABLE_COMMAND] if fails else []

    assert form_checks(_proposal(when), hook_stages=_HOOKS) == expected


@pytest.mark.parametrize(
    ("when", "requirement", "fails"),
    [
        (
            "`pre-commit run sloth-render` runs",
            "The hook `sloth-render` SHALL render the SLOs.",
            False,
        ),
        ("`pre-commit run sloth-render` runs", "The item SHALL pass its proof.", True),
        (
            "a page that holds no `pre-commit run sloth-render` is read",
            "The item SHALL pass.",
            False,
        ),
        ("`pre-commit run sloth-render` (target) runs", "The item SHALL pass.", False),
        ("`pre-commit run kube-linter` runs", "The hook `kube-linter` SHALL run.", True),
        ("`pre-commit run check` runs", "The check SHALL pass.", True),
        ("`pre-commit run test` runs", "The test SHALL pass.", True),
        ("`pre-commit run ruf` runs", "The hook ruff SHALL pass.", True),
        ("`pre-commit run sloth` runs", "The hook sloth-render SHALL pass.", True),
        ("`pre-commit run sloth-render` runs", "The hook sloth-render SHALL render.", True),
        (
            "`pre-commit run sloth-render` runs",
            "The command `pre-commit run sloth-render` SHALL pass.",
            False,
        ),
        (
            "`pre-commit run sloth-render` runs",
            "The `a` hook sloth-render and `b` SHALL pass.",
            True,
        ),
        (
            "`pre-commit run sloth-render` runs",
            "The `a` hook `x sloth-render y` and `b` SHALL pass.",
            False,
        ),
        (
            "`pre-commit run sloth-render` runs",
            "The `` ` `` and sloth-render `b` SHALL pass.",
            True,
        ),
        ("`pre-commit run check` runs and no check fails", "The item SHALL pass.", True),
        ("`pre-commit run test` runs and not one test is red", "The item SHALL pass.", True),
        (
            "`pre-commit run check` runs; the check (target) is skipped",
            "The item SHALL pass.",
            True,
        ),
        ("`pre-commit run test` runs; test (example) is skipped", "The item SHALL pass.", True),
        ("a page with no `pre-commit run check` is read", "The item SHALL pass.", False),
        ("`pre-commit run check` (target) runs", "The item SHALL pass.", False),
        ("a page with no ``pre-commit run check`` is read", "The item SHALL pass.", False),
        ("run ``pre-commit run check`` (target)", "The item SHALL pass.", False),
    ],
    ids=[
        "named-by-the-requirement",
        "unnamed",
        "negated",
        "marked-target",
        "stage-mismatch",
        "id-inside-a-word-check",
        "id-inside-a-word-test",
        "id-prefix-of-a-word",
        "id-prefix-of-a-hook",
        "named-in-plain-words",
        "named-in-a-command",
        "plain-word-between-two-code-spans",
        "id-inside-one-code-span-among-others",
        "plain-word-after-a-code-span-of-backticks",
        "plain-word-after-a-negation-check",
        "plain-word-after-a-negation-test",
        "plain-word-before-a-target-mark-check",
        "plain-word-before-an-example-mark-test",
        "code-span-after-a-negation",
        "code-span-before-a-target-mark",
        "code-span-of-double-backticks-after-a-negation",
        "code-span-of-double-backticks-before-a-target-mark",
    ],
)
def test_a_hook_that_the_requirement_names_needs_no_resolution(
    when: str, requirement: str, fails: bool
) -> None:
    """A plan that adds a hook names it in its requirement, so the hook is not in the config of
    the commit yet. An unnamed unknown hook, and a hook of the config that does not run in the
    stage of the command, still fail (#9580)."""
    expected = [JobCheck.UNRUNNABLE_COMMAND] if fails else []

    assert form_checks(_proposal(when, requirement=requirement), hook_stages=_HOOKS) == expected


def test_a_lone_backtick_of_the_name_does_not_pair_with_a_span_of_the_requirement() -> None:
    """A code span ends at the end of its paragraph, so a backtick in the name of a criterion
    cannot open a span that a backtick in the requirement closes."""
    base = _proposal(
        "`pre-commit run sloth-render` runs", requirement="The sloth-render `b` SHALL run."
    )
    criterion = base.acceptance_criteria[0].model_copy(update={"name": "A lone ` tick"})
    proposal = base.model_copy(update={"acceptance_criteria": [criterion]})

    assert form_checks(proposal, hook_stages=_HOOKS) == [JobCheck.UNRUNNABLE_COMMAND]


def test_a_pre_commit_command_with_no_hook_table_is_not_checked() -> None:
    """The check reads the config of the commit. With no config, the round names no hook."""
    assert form_checks(_proposal("`pre-commit run kube-linter` runs")) == []


def test_the_hook_stages_come_from_the_hook_the_default_or_the_manifest() -> None:
    """A hook has its own `stages`, else a local hook has `default_stages`, else all stages. A
    hook of a remote repository with no `stages` in the config can have them in its manifest,
    which the check does not read, so it takes any stage."""
    config = """
default_stages: [pre-commit]
repos:
  - repo: local
    hooks:
      - id: own
        stages: [manual, commit]
      - id: inherited
  - repo: https://example.com/hooks
    rev: v1
    hooks:
      - id: remote
"""

    assert precommit_hook_stages(config) == {
        "own": frozenset({"manual", "pre-commit"}),
        "inherited": frozenset({"pre-commit"}),
        "remote": None,
    }


def _steps(store: InMemoryRoadmapStore, source: Path) -> list[tuple[str, dict[str, Any]]]:
    """The instructions and the request document of the two model steps of one round: the
    proposal, and the investigation of the fact that the proposal leaves open."""
    seed_new_items(store, ("P1-High",))
    settled = _proposal("a person reads the item")
    fact = QuestionAnswer(question="Where is the sample function?", answer="?", kind="fact")
    client = MockLLMClient(settled.model_copy(update={"key_questions": [fact]}))
    script = Script(settled)
    plan_refine(
        store,
        repo=REPO,
        source=source,
        model=client,
        investigator=script.model(),
        verifier=ApprovingVerifier(),
    )
    system, document, _ = client.calls[0]
    asked = next(
        part.content for part in script.seen[0][0].parts if isinstance(part, UserPromptPart)
    )
    return [
        (system, json.loads(document)),
        (script.instructions[0] or "", json.loads(str(asked))),
    ]


@pytest.mark.parametrize(
    ("config", "listed"),
    [
        (
            """
repos:
  - repo: local
    hooks:
      - id: kube-linter
        stages: [manual]
      - id: ruff
        stages: [pre-push, commit]
  - repo: https://example.com/hooks
    rev: v1
    hooks:
      - id: check-yaml
""",
            [
                {"id": "kube-linter", "stages": ["manual"]},
                {"id": "ruff", "stages": ["pre-commit", "pre-push"]},
                {"id": "check-yaml", "stages": []},
            ],
        ),
        (None, []),
        ("repos: [", []),
    ],
    ids=["hooks-of-the-commit", "no-config", "config-that-does-not-parse"],
)
def test_each_step_gets_the_hooks_of_the_commit_with_their_stages(
    store: InMemoryRoadmapStore, git_repo: Path, config: str | None, listed: list[dict[str, Any]]
) -> None:
    """The model reads the hooks that the form check reads, so it can name one that runs. A hook
    with no stage in the config has an empty list of stages (#11252)."""
    if config is not None:
        (git_repo / ".pre-commit-config.yaml").write_text(config, encoding="utf-8")

    assert [request["precommit_hooks"] for _, request in _steps(store, git_repo)] == [
        listed,
        listed,
    ]


def test_the_instructions_name_no_hook_that_the_request_does_not_list(
    store: InMemoryRoadmapStore, git_repo: Path
) -> None:
    """The instructions go to each repository, so they point to the list and name no hook of one
    repository. The repository has no config, so its list is empty and only the placeholder of an
    id passes the form check of the commands (#11252)."""
    steps = [
        (
            "`precommit_hooks`" in instructions,
            unrunnable_commands(instructions, hook_stages={"<id>": None}),
        )
        for instructions, _ in _steps(store, git_repo)
    ]

    assert steps == [(True, []), (True, [])]


def test_unrunnable_commands_names_each_command_once_with_its_reason() -> None:
    """The text of one part gives one line for each command that cannot run."""
    lines = unrunnable_commands(
        "`devops ci --check` and `devops ci --check` and `pre-commit run kube-linter`",
        hook_stages=_HOOKS,
    )

    assert len(lines) == 2
    assert "devops ci" in lines[0]
    assert "--hook-stage manual" in lines[1]


def test_the_hook_stage_refusal_names_the_stage_of_the_command() -> None:
    """The refusal names the stage that the command requests, not the stage `pre-commit`."""
    lines = unrunnable_commands(
        "`pre-commit run openspec-archived --hook-stage pre-push` passes",
        hook_stages={"openspec-archived": frozenset({"manual"})},
    )

    assert len(lines) == 1
    assert "the hook does not run in the stage pre-push" in lines[0]
    assert "--hook-stage manual" in lines[0]


def test_the_hook_stage_refusal_names_pre_commit_when_the_command_names_no_stage() -> None:
    """A command with no `--hook-stage` requests the stage `pre-commit`."""
    lines = unrunnable_commands(
        "`pre-commit run openspec-archived` passes",
        hook_stages={"openspec-archived": frozenset({"manual"})},
    )

    assert len(lines) == 1
    assert "the hook does not run in the stage pre-commit" in lines[0]


def test_the_hook_stage_refusal_names_the_way_out_for_a_stage_that_the_change_adds() -> None:
    """A change that adds the stage uses another command that proves the criterion."""
    lines = unrunnable_commands(
        "`pre-commit run openspec-archived --hook-stage pre-push` passes",
        hook_stages={"openspec-archived": frozenset({"manual"})},
    )

    assert len(lines) == 1
    assert (
        "if the change adds the stage, use another command that proves the criterion, "
        "for example the command that CI runs"
    ) in lines[0]


_OLD_RULES = "2026-12-01T00:00:00+00:00"


def _ready_with_section(store: InMemoryRoadmapStore, command: str, *, rules: str) -> Item:
    """A Ready item that refine wrote with `rules`, whose section names `command` as a proof."""
    body = (
        "A person wrote this.\n\n"
        f"{CONST_ROADMAP_REFINE_START_MARKER}\n"
        "### Proposed design\n\n"
        f"- **WHEN** `{command}` runs\n"
        f"{CONST_ROADMAP_REFINE_END_MARKER}\n"
    )
    number = seed_item(store, "Ready", "P1-High", body=body, refined=True)
    item = require_item(store, number)
    store.set_marks(
        item,
        {
            RefineRecordKey.BODY_HASH: body_hashes(item.body)[0],
            RefineRecordKey.SECTION_HASH: "section",
            RefineRecordKey.RULES: rules,
        },
    )
    return require_item(store, number)


@pytest.mark.parametrize(
    ("command", "rules", "due"),
    [
        ("uv run devops ci --check --only k8s", _OLD_RULES, True),
        (
            "uv run devops ci --check --only k8s",
            CONST_ROADMAP_REFINE_RULES_SINCE.isoformat(),
            False,
        ),
        ("uv run devops docs check", _OLD_RULES, False),
    ],
    ids=["old-section-with-a-deleted-command", "section-of-the-current-rules", "command-that-runs"],
)
def test_a_ready_item_whose_old_section_names_a_deleted_command_gets_one_new_round(
    store: InMemoryRoadmapStore, command: str, rules: str, due: bool
) -> None:
    """The stage job plans from the section of a Ready item, so a deleted command in a section
    that older rules wrote must give a new round. A round records the current rules, so the item
    gets the one round and no more."""
    item = _ready_with_section(store, command, rules=rules)

    assert bool(_refinable([item], unrefined_ready=False)) is due
