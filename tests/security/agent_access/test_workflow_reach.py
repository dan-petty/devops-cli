"""What a workflow lets an outsider start, and what its token can change."""

from __future__ import annotations

import pytest

from devops_cli.security.agent_access.workflow_reach import WorkflowReach, read_workflow
from tests.security.agent_access.sample_repositories import (
    AGENT_ON_COMMENTS,
    LABEL_ON_OUTSIDE_PULL_REQUEST,
    READ_ONLY_CI,
)


def _read(text: str) -> WorkflowReach:
    reach = read_workflow("w.yml", text)
    assert reach is not None
    return reach


def _job(job: str, head: str = "on: issues\npermissions: {contents: write}") -> WorkflowReach:
    return _read(f"{head}\njobs:\n  a: {job}\n")


def test_an_agent_that_answers_comments_can_write_for_an_outsider() -> None:
    reach = _read(AGENT_ON_COMMENTS)

    assert reach.outsider_events == ("issue_comment",)
    assert reach.writes == ("contents", "pull-requests")
    assert reach.agent_writes
    assert reach.outsider_can_write


def test_a_read_only_workflow_gives_an_outsider_nothing() -> None:
    assert not _read(READ_ONLY_CI).outsider_can_write
    assert _read(LABEL_ON_OUTSIDE_PULL_REQUEST).outsider_can_write


def test_the_permissions_of_a_job_replace_those_of_the_workflow() -> None:
    assert _job("{permissions: {contents: read}}").writes == ()
    assert _job("{permissions: write-all}").writes == (
        "actions",
        "contents",
        "deployments",
        "packages",
        "pages",
        "pull-requests",
    )
    assert _job("{permissions: read-all}").writes == ()


def test_a_workflow_with_no_permissions_is_not_taken_for_a_safe_one() -> None:
    reach = _job("{steps: []}", head="on: issues")

    assert reach.writes is None
    assert not reach.outsider_can_write


@pytest.mark.parametrize(
    ("step", "agent"),
    [
        ("{uses: openai/codex-action@v1}", True),
        ("{uses: someone/claude-code-action-docs@v1}", False),
        ("{run: claude --model x -p 'fix it'}", True),
        ("{run: codex exec 'fix it'}", True),
        ("{run: gemini --prompt 'fix it'}", True),
        ("{run: cat docs/claude.md && grep -p x}", False),
        ("{run: npm install codex}", False),
    ],
)
def test_a_step_that_runs_an_agent_is_known(step: str, agent: bool) -> None:
    assert _job(f"{{steps: [{step}]}}").runs_agent is agent


@pytest.mark.parametrize(
    ("step", "refuses"),
    [
        ("{uses: anthropics/claude-code-action@v1}", True),
        ("{uses: anthropics/claude-code-action@v1, with: {prompt: triage}}", True),
        ("{uses: anthropics/claude-code-action@v1, with: {allowed_non_write_users: '*'}}", False),
        ("{uses: openai/codex-action@v1}", True),
        ("{uses: google-github-actions/run-gemini-cli@v0}", False),
        ("{run: claude -p triage}", False),
    ],
)
def test_an_action_that_refuses_outsiders_is_known(step: str, refuses: bool) -> None:
    assert _job(f"{{steps: [{step}]}}").agent_refuses_outsiders is refuses


def test_an_agent_in_a_read_only_job_does_not_write() -> None:
    reach = _read(
        """
on: issues
permissions: {contents: read}
jobs:
  think: {steps: [{uses: openai/codex-action@v1}]}
  write: {permissions: {contents: write}, steps: [{run: make release}]}
"""
    )

    assert reach.runs_agent
    assert not reach.agent_writes


def test_a_condition_counts_only_when_each_writing_job_has_one() -> None:
    limit = "if: github.event.comment.author_association == 'OWNER'"
    one = f"on: issue_comment\npermissions: write-all\njobs:\n  a:\n    {limit}\n"

    assert _read(one).limits_actor
    assert not _read(f"{one}  b: {{steps: []}}\n").limits_actor


def test_a_comment_that_accepts_the_trigger_is_read() -> None:
    accepted = LABEL_ON_OUTSIDE_PULL_REQUEST.replace(
        "on: pull_request_target",
        "on: pull_request_target # zizmor: ignore[dangerous-triggers] reads no code",
    )

    assert _read(accepted).accepted
    assert not _read(LABEL_ON_OUTSIDE_PULL_REQUEST).accepted


def test_app_tokens_and_shared_workflows_are_noted() -> None:
    assert _job("{steps: [{uses: actions/create-github-app-token@v2}]}").uses_app_token
    assert _job("{uses: example/shared/.github/workflows/ci.yml@v1}").calls_shared_workflow


@pytest.mark.parametrize("text", ["", "a: [", "- a", "on: push", "jobs: 3"])
def test_text_that_is_no_workflow_gives_nothing(text: str) -> None:
    assert read_workflow("w.yml", text) is None
