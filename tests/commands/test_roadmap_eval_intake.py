"""`devops roadmap eval intake` (#3185): the intake duplicate evaluation lives in the `eval` group.
The scoring itself is tested in `tests/roadmap/test_roadmap_duplicate_eval.py`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Cli = Callable[..., Any]


def test_the_eval_group_lists_the_intake_evaluation(cli: Cli) -> None:
    result = cli("roadmap", "eval", "intake", "--help")
    assert (result.exit_code, "--dry-run" in result.output) == (0, True)


def test_the_old_top_level_name_is_gone(cli: Cli) -> None:
    result = cli("roadmap", "intake-eval")
    assert result.exit_code == 2
    listing = cli("roadmap", "--help").output
    assert "intake-eval" not in listing


def test_eval_intake_priority_scores_17_cases_with_zero_github_requests(
    cli: Cli, model_fake: Any, keyring_store: Any
) -> None:
    """`devops roadmap eval intake --priority` prints 17 lines, >=13 matches, P0 on #9468/#9478/#9502."""
    import json

    from devops_cli.roadmap.priority_eval import load_priority_cases
    from tests.support.roadmap_intake import DEFAULT_PROPOSAL

    cases = load_priority_cases()
    by_title = {case.title: case for case in cases}

    def answer(prompt: str) -> str:
        sent = json.loads(prompt)
        case = by_title[sent["title"]]
        payload: dict[str, Any] = {
            **DEFAULT_PROPOSAL,
            "priority": case.model_priority,
            "priority_facts": [
                {"criterion": f.criterion, "quote": f.quote} for f in case.model_facts
            ],
        }
        if case.model_evidence is not None:
            payload["evidence"] = {
                "kind": case.model_evidence.kind,
                "value": case.model_evidence.value,
            }
        return json.dumps(payload)

    model_fake.answer(answer)
    result = cli("roadmap", "eval", "intake", "--priority")

    assert result.exit_code == 0, result.output
    assert "0 GitHub request(s)" in result.output
    assert "17 of 17 case(s)" in result.output
    for case in cases:
        assert case.name in result.output
    for p0_name in (
        "dan-petty/devops-cli#9468",
        "dan-petty/devops-cli#9478",
        "dan-petty/devops-cli#9502",
    ):
        assert any(
            p0_name in line and "run P0-Critical" in line for line in result.output.splitlines()
        ), p0_name


def test_eval_intake_priority_dry_run_makes_no_calls_and_lists_17_cases(
    cli: Cli, model_fake: Any, process_fake: Any
) -> None:
    """`--priority --dry-run` makes no model call or request and lists all 17 cases."""
    from devops_cli.roadmap.priority_eval import load_priority_cases

    cases = load_priority_cases()
    result = cli("roadmap", "eval", "intake", "--priority", "--dry-run")

    assert result.exit_code == 0, result.output
    assert (model_fake.call_count, process_fake.calls) == (0, [])
    for case in cases:
        assert f"- {case.name}: 1 intake call" in result.output


def test_eval_intake_priority_exits_one_when_pass_bar_fails(
    cli: Cli, model_fake: Any, keyring_store: Any
) -> None:
    """`--priority` exits 1 when fewer than 13 cases match the corrected priority."""
    import json

    from tests.support.roadmap_intake import DEFAULT_PROPOSAL

    model_fake.answer(lambda _prompt: json.dumps({**DEFAULT_PROPOSAL, "priority": "P3-Low"}))
    result = cli("roadmap", "eval", "intake", "--priority")

    assert result.exit_code == 1
    assert "pass bar" in result.output.casefold()


def test_eval_intake_priority_exits_one_and_names_failed_case_when_model_raises(
    cli: Cli, model_fake: Any, keyring_store: Any
) -> None:
    """`--priority` exits 1 and names the failed case when the model call raises."""
    import json

    from devops_cli.roadmap.priority_eval import load_priority_cases
    from tests.support.roadmap_intake import DEFAULT_PROPOSAL

    cases = load_priority_cases()
    failing = cases[0]
    by_title = {case.title: case for case in cases}

    def answer(prompt: str) -> str:
        sent = json.loads(prompt)
        if sent["title"] == failing.title:
            raise RuntimeError("simulated model crash")
        case = by_title[sent["title"]]
        return json.dumps(
            {
                **DEFAULT_PROPOSAL,
                "priority": case.model_priority,
                "priority_facts": [
                    {"criterion": f.criterion, "quote": f.quote} for f in case.model_facts
                ],
            }
        )

    model_fake.answer(answer)
    result = cli("roadmap", "eval", "intake", "--priority")

    assert result.exit_code == 1
    assert f"ERROR: {failing.name}:" in result.output
