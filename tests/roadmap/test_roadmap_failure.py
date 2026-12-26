"""The failure taxonomy of the implement job (#3065): the classifier, and the table of default
actions.

The classifier is a pure function, so these tests give it text and read the class. The excerpts
marked with an issue number are real: they are the text of a stop comment, an agent message or a
pull request in that issue. The others are the messages that the job itself writes for the cause.
"""

from __future__ import annotations

from datetime import timedelta
from typing import NamedTuple

import pytest

from devops_cli.ai.client.models import (
    AgentLimitReachedError,
    AIClientError,
    AIKeySpendLimitError,
    OutputTokenLimitError,
    StructuredOutputValidationError,
    spend_limit_error,
)
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubOperationError,
    GitOperationError,
    RoadmapStageError,
    ToolExecutionError,
)
from devops_cli.exceptions.roadmap import RoadmapItemChangedError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap import failure as failure_module
from devops_cli.roadmap.failure import (
    ACTION_BY_CLASS,
    FailureAction,
    FailureClass,
    FailureEvidence,
    action_for,
    classify_failure,
    failure_lines,
    left_action,
)
from devops_cli.roadmap.job_result import INFRA_CLASSES

TEXTS = MESSAGES.roadmap

# #2175, the stop comment of group 2: the check `mypy --strict` failed on a test file.
EXCERPT_2175 = (
    "uv run mypy --strict -- test_get_ollama_semaphore.py exited with status 1.\n"
    'test_get_ollama_semaphore.py:5: error: Skipping analyzing "devops_cli.ai.client.unified": '
    "module is installed, but missing library stubs or py.typed marker  [import-untyped]\n"
    "test_get_ollama_semaphore.py:9: error: Function is missing a return type annotation  "
    "[no-untyped-def]\n"
    "Found 2 errors in 1 file (checked 1 source file)"
)
# #2735, the stop comment of group 1: the tool `edit_file` came back as a retry six times.
EXCERPT_2735 = (
    "UnexpectedModelBehavior: Tool 'edit_file' exceeded max retries count of 5. Consider raising "
    "the retry limit, or see the docs on tool retries: "
    "https://pydantic.dev/docs/ai/tools-toolsets/tools-advanced/#tool-retries\n"
    "Refused commands: 0. Other retries: 6."
)
# #2747, the stop comment of group 1: Ollama could not parse the call of the model.
EXCERPT_2747 = (
    "ModelHTTPError: HTTP 400, model devops-coder, body: litellm.BadRequestError: "
    "Ollama_chatException - KeyError: <text>, Got unexpected response from Ollama: "
    "{<text>: <text>}\nRefused commands: cd 2, python 1. Other retries: 0."
)
# #3484, the docs step in a target repository: the installed copy of the command wrote outside the
# worktree, to a path that the Job mounts read-only.
EXCERPT_3484 = (
    "uv run devops docs generate --sync-readme exited with status 1.\n"
    "OSError: [Errno 30] Read-only file system: '/app/docs'"
)
# #2924, the review notes of the pull request: ten tests failed on the base.
EXCERPT_2924 = (
    "Fail-to-pass run (`uv run devops test fail-to-pass --base origin/main`): 10 tests failed on "
    "the base and pass now"
)
# #11389, the log of the implement Jobs of 2026-12-14: a warning quotes a source line of a library,
# and the CLI stopped at its first model call.
ERROR_LINE = "✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated"
EXCERPT_11389 = f"    return self.x()  # pyright: ignore[reportPrivateUsage]\n{ERROR_LINE}"


REAL = [
    pytest.param(FailureEvidence(text=EXCERPT_2175), FailureClass.TYPES, id="2175-mypy"),
    pytest.param(
        FailureEvidence(text=EXCERPT_2735), FailureClass.REFUSED_TOOL, id="2735-tool-retries"
    ),
    pytest.param(FailureEvidence(text=EXCERPT_2747), FailureClass.PARSER, id="2747-ollama-parser"),
    pytest.param(FailureEvidence(text=EXCERPT_2924), FailureClass.TEST, id="2924-tests-failed"),
]

FROM_THE_JOB = [
    pytest.param(
        FailureEvidence(text="ModelHTTPError: HTTP 503, model devops-coder, body: unavailable"),
        FailureClass.PROVIDER,
        id="provider-503",
    ),
    pytest.param(
        FailureEvidence(text="ModelHTTPError: HTTP 429, model devops-coder, rate limit"),
        FailureClass.PROVIDER,
        id="provider-429",
    ),
    # A refused thread or process start of a local command holds `temporarily unavailable`, but no
    # model provider failed (#8036).
    *[
        pytest.param(FailureEvidence(text=text), FailureClass.CI_INFRA, id=case_id)
        for case_id, text in {
            "local-start-threaded-lstat": (
                "git add -A failed: unable to create threaded lstat: "
                "Resource temporarily unavailable"
            ),
            "local-start-fork-failed": (
                "git add -A failed: fork failed: Resource temporarily unavailable"
            ),
            "local-start-cannot-fork": (
                "git add -A failed: cannot fork: Resource temporarily unavailable"
            ),
            "local-start-spawn-worker": (
                "OS can't spawn worker thread: Resource temporarily unavailable (os error 11)"
            ),
            "local-start-new-thread": "RuntimeError: can't start new thread",
            "local-start-pthread-create": (
                "pthread_create failed: Resource temporarily unavailable"
            ),
        }.items()
    ],
    pytest.param(
        FailureEvidence(text="provider returned 429: temporarily unavailable"),
        FailureClass.PROVIDER,
        id="provider-unavailable-words",
    ),
    pytest.param(
        FailureEvidence(text="APIConnectionError: Connection error."),
        FailureClass.PROVIDER,
        id="provider-connection",
    ),
    pytest.param(
        FailureEvidence(
            text=f"✗ Could not run the stage Job: {spend_limit_error(403, 'Key limit exceeded')}"
        ),
        FailureClass("spend_limit"),
        id="spend-limit",
    ),
    pytest.param(
        FailureEvidence(
            text=TEXTS.implement_stop_program_failed.format(
                command="uv run pytest", status=1, output="FAILED tests/test_x.py::test_y"
            )
        ),
        FailureClass.TEST,
        id="test-pytest",
    ),
    pytest.param(
        FailureEvidence(text="ruff-check....Failed\nE501 Line too long"),
        FailureClass.LINT,
        id="lint-ruff",
    ),
    pytest.param(
        FailureEvidence(
            text=TEXTS.agent_hooks_failed.format(check="pre-push", rounds=3), check="pre-push"
        ),
        FailureClass.LINT,
        id="lint-hooks",
    ),
    pytest.param(
        FailureEvidence(text=TEXTS.draft_unticked_tasks.format(count=1)),
        FailureClass.PLAN_DEFECT,
        id="plan-unticked-tasks",
    ),
    pytest.param(
        FailureEvidence(text="The review of the plan found an open finding."),
        FailureClass.PLAN_DEFECT,
        id="plan-open-finding",
    ),
    pytest.param(
        FailureEvidence(text="The function is already deleted in the current codebase."),
        FailureClass.PREMISE_FALSE,
        id="premise-already-deleted",
    ),
    pytest.param(
        FailureEvidence(text="The premise is false: the flag does not exist."),
        FailureClass.PREMISE_FALSE,
        id="premise-said",
    ),
    pytest.param(FailureEvidence(exit_status=137), FailureClass.OOM, id="oom-exit-status"),
    pytest.param(
        FailureEvidence(text="The container was OOMKilled."), FailureClass.OOM, id="oom-text"
    ),
    pytest.param(
        FailureEvidence(
            text=TEXTS.implement_stop_program_failed.format(
                command="uv run pytest", status=137, output=""
            ),
        ),
        FailureClass.OOM,
        id="oom-command-killed",
    ),
    pytest.param(FailureEvidence(exit_status=124), FailureClass.TIMEOUT, id="timeout-exit-status"),
    pytest.param(
        FailureEvidence(text="TimeoutExpired: Command timed out after 900 seconds"),
        FailureClass.TIMEOUT,
        id="timeout-command",
    ),
    pytest.param(
        FailureEvidence(refusal="Command 'curl' is not allowed."),
        FailureClass.REFUSED_TOOL,
        id="refused-tool",
    ),
    pytest.param(
        FailureEvidence(text=TEXTS.implement_stop_rebase.format(branch="main", output="CONFLICT")),
        FailureClass.CONFLICT,
        id="conflict-rebase",
    ),
    pytest.param(
        FailureEvidence(text=TEXTS.implement_stop_checks_unread),
        FailureClass.CI_INFRA,
        id="infra-checks-unread",
    ),
    pytest.param(
        FailureEvidence(text="The check Static Analysis failed.", check="Static Analysis"),
        FailureClass.LINT,
        id="check-name-static",
    ),
    pytest.param(
        FailureEvidence(text="The check Tests & Coverage failed.", check="Tests & Coverage"),
        FailureClass.TEST,
        id="check-name-tests",
    ),
    pytest.param(
        FailureEvidence(text="The check Fail-to-Pass Check failed.", check="Fail-to-Pass Check"),
        FailureClass.TEST,
        id="check-name-fail-to-pass",
    ),
    pytest.param(
        FailureEvidence(text="The check Test Job Duration failed.", check="Test Job Duration"),
        FailureClass.CI_INFRA,
        id="check-name-duration-is-no-test",
    ),
    pytest.param(
        FailureEvidence(text="The check Service Image failed.", check="Service Image"),
        FailureClass.CI_INFRA,
        id="check-name-image",
    ),
    pytest.param(FailureEvidence(), FailureClass.CI_INFRA, id="nothing-is-ci-infra"),
    pytest.param(
        FailureEvidence(text="Something that no rule knows."),
        FailureClass.CI_INFRA,
        id="unknown-is-ci-infra",
    ),
]


@pytest.mark.parametrize(("evidence", "expected"), [*REAL, *FROM_THE_JOB])
def test_the_classifier_maps_each_excerpt_to_its_class(
    evidence: FailureEvidence, expected: FailureClass
) -> None:
    assert classify_failure(evidence) is expected


# A stop of the job whose cause has no class from its site: the reason, the expected class, the
# check and the log of the check. The stop texts are synthetic: the stop comments of the window of
# #3476 hold the task text and the agent text of other items, so they are no fixture. Each case
# follows a pattern that the issue counts, with the messages of the job as they read now. The five
# classes that a site sets are not here: the classifier does not return them.
CLAIM = (
    "I have successfully completed the task. The item is already implemented and all acceptance "
    "criteria are met."
)


class Stop(NamedTuple):
    reason: str
    expected: FailureClass
    check: str = ""
    log: str = ""
    exit_status: int | None = None


STOPS = [
    pytest.param(
        Stop(
            TEXTS.agent_hooks_failed.format(check="pre-push", rounds=3),
            FailureClass.LINT,
            check="pre-push",
            log="ruff-check....Failed\nE501 Line too long",
        ),
        id="hooks-lint",
    ),
    pytest.param(
        Stop(
            TEXTS.agent_hooks_failed.format(check="pre-push", rounds=3),
            FailureClass.TYPES,
            check="pre-push",
            log="mypy....Failed\na.py:3: error: bad  [misc]",
        ),
        id="hooks-types",
    ),
    pytest.param(
        Stop(
            TEXTS.agent_hooks_failed.format(check="pre-push", rounds=3),
            FailureClass.TEST,
            check="pre-push",
            log="FAILED tests/test_x.py::test_y - AssertionError\n1 failed, 3 passed",
        ),
        id="hooks-test",
    ),
    pytest.param(
        Stop(
            "",
            FailureClass.TEST,
            check="Tests & Coverage",
            log="FAILED tests/test_x.py::test_y\n1 failed",
        ),
        id="scoped-log-decides-with-no-reason",
    ),
    pytest.param(Stop(EXCERPT_2735, FailureClass.REFUSED_TOOL), id="tool-retries-exceeded"),
    pytest.param(Stop(EXCERPT_2747, FailureClass.PARSER), id="ollama-parser"),
    pytest.param(
        Stop("ModelHTTPError: HTTP 503, model m, body: unavailable", FailureClass.PROVIDER),
        id="provider-503",
    ),
    pytest.param(
        Stop(
            "ModelHTTPError: HTTP 503, model m",
            FailureClass.PROVIDER,
            check="Tests & Coverage",
            log="FAILED tests/test_x.py::test_y",
        ),
        id="a-provider-error-in-a-fix-step-beats-the-log-of-the-check",
    ),
    pytest.param(
        Stop(
            TEXTS.implement_stop_program_failed.format(command="uv run x", status=137, output=""),
            FailureClass.OOM,
            exit_status=137,
        ),
        id="command-killed",
    ),
    pytest.param(
        Stop(
            TEXTS.implement_stop_rebase.format(branch="main", output="CONFLICT (content)"),
            FailureClass.CONFLICT,
        ),
        id="rebase-conflict",
    ),
    pytest.param(
        Stop(TEXTS.implement_stop_checks_unread, FailureClass.CI_INFRA),
        id="checks-unread",
    ),
    pytest.param(
        Stop(TEXTS.agent_no_commit, FailureClass.CI_INFRA),
        id="a-no-change-reason-alone-is-ci-infra",
    ),
]


def _class_of_stop(stop: Stop) -> FailureClass:
    return classify_failure(
        FailureEvidence(
            text=stop.reason, exit_status=stop.exit_status, check=stop.check, log=stop.log
        )
    )


@pytest.mark.parametrize("stop", STOPS)
def test_each_synthetic_stop_text_has_its_class(stop: Stop) -> None:
    assert _class_of_stop(stop) is stop.expected


def test_the_words_already_implemented_do_not_give_premise_false() -> None:
    """The claim of the agent is no evidence (#2116): the evidence has no field for it, and the
    reason of a run with no commit is not read for it."""
    assert "agent" not in FailureEvidence._fields
    assert classify_failure(FailureEvidence(text=TEXTS.agent_no_commit)) is (FailureClass.CI_INFRA)
    assert classify_failure(FailureEvidence(text=f"{CLAIM}\n{EXCERPT_2175}")) is FailureClass.TYPES


# The classes that a site of a job sets, or that only a record of an earlier job holds, and that
# the classifier never returns.
TYPED_BY_SITE = {
    FailureClass.NO_CHANGE_IN_FIX,
    FailureClass.TESTS_LOST,
    FailureClass.HEAD_MOVED,
    FailureClass.OUTPUT_CAP,
    FailureClass.LIMIT_REACHED,
    FailureClass.OUTSIDE_PLAN,
    FailureClass.GIT_CONFIG,
    FailureClass.REFUSED_REPLY,
    # The refine round passes it for a proposal that fails a form check (#6327).
    FailureClass.FORM_CHECK,
    # The publish phase of `infra-plan` sets it for an exit with no typed error (#10277).
    FailureClass.INFRA_PLAN_PUBLISH,
    # The publish phase of `infra-plan` sets it for a posted plan with status `failed` (#10489).
    FailureClass.INFRA_PLAN,
    # A git call that kept failing on the network raises `GitNetworkError` (#10637).
    FailureClass.NETWORK,
    # The Service marks a Workflow that it ended for an unschedulable pod (#10639).
    FailureClass.UNSCHEDULABLE,
    # The watch row passes it for a verdict label that is not the recorded verdict (#11646).
    FailureClass.VERDICT_MISMATCH,
    *(
        (getattr(FailureClass, "PLAN_UNREADABLE"),)
        if hasattr(FailureClass, "PLAN_UNREADABLE")
        else ()
    ),
}


def test_the_classifier_never_returns_a_class_that_a_site_sets() -> None:
    from_classifier = {case.values[1] for case in [*REAL, *FROM_THE_JOB]}
    from_stops = {case.values[0].expected for case in STOPS}
    of_own_tests = {FailureClass.READ_ONLY_PATH, FailureClass.JOB_START_FAILED}
    assert not (from_classifier | from_stops) & TYPED_BY_SITE
    assert from_classifier | from_stops | TYPED_BY_SITE | of_own_tests == set(FailureClass)


@pytest.mark.parametrize(
    "text",
    [
        EXCERPT_3484,
        "OSError: [Errno 30] Read-only file system: '/app/docs'",
        "git: error: unable to write the file: EROFS",
    ],
)
def test_a_write_to_a_read_only_path_is_the_class_read_only_path_and_is_not_retried(
    text: str,
) -> None:
    klass = classify_failure(FailureEvidence(text=text))

    assert klass is FailureClass.READ_ONLY_PATH
    assert action_for(klass) is FailureAction.WAIT


def _ended_job(text: str, *, result: str | None = "", tokens: int | None = 0) -> FailureClass:
    """The class of a Job that exited with status 1 and the log `text`, with the report values."""
    return classify_failure(FailureEvidence(text=text, exit_status=1, result=result, tokens=tokens))


def test_the_log_of_2026_12_14_gives_job_start_failed() -> None:
    """The names of the check tools in the log do not change the class (#11389)."""
    assert (_ended_job(EXCERPT_11389), _ended_job(ERROR_LINE)) == (
        FailureClass.JOB_START_FAILED,
        FailureClass.JOB_START_FAILED,
    )
    assert action_for(FailureClass.JOB_START_FAILED) is FailureAction.RETRY


@pytest.mark.parametrize(
    ("text", "result", "tokens", "expected"),
    [
        pytest.param(EXCERPT_11389, None, None, FailureClass.TYPES, id="no-report-values"),
        pytest.param(EXCERPT_11389, "", None, FailureClass.TYPES, id="no-token-count"),
        pytest.param(ERROR_LINE, "", 40, FailureClass.CI_INFRA, id="a-model-call"),
        pytest.param(ERROR_LINE, "stopped", 0, FailureClass.CI_INFRA, id="a-recorded-result"),
        pytest.param(
            "✗ Failed: the checks did not pass", "", 0, FailureClass.CI_INFRA, id="no-error-code"
        ),
        pytest.param(
            f"MemoryError\n{ERROR_LINE}", "", 0, FailureClass.OOM, id="a-cause-goes-first"
        ),
        pytest.param(
            "src/a.py:3: error: Incompatible return value type [return-value]",
            "",
            0,
            FailureClass.TYPES,
            id="a-real-type-error",
        ),
    ],
)
def test_a_log_that_shows_no_start_failure_keeps_its_class(
    text: str, result: str | None, tokens: int | None, expected: FailureClass
) -> None:
    """The class needs an error line with a code, an empty result and 0 tokens (#11389)."""
    assert _ended_job(text, result=result, tokens=tokens) is expected


# The stop of #7654: `publish` refused a workflow file that the plan did not name (#9265).
STOP_7654 = (
    "PublishRefusedError: The patch is refused: `.github/workflows/image-scan-pr.yml` is a "
    "workflow file that the plan does not name"
)


def test_a_refused_workflow_file_is_a_plan_defect_that_is_not_retried() -> None:
    """A retry meets the same refusal, so the refusal is no cut of the infrastructure (#9265)."""
    klass = classify_failure(FailureEvidence(text=STOP_7654))

    assert (klass, left_action(klass, None) is FailureAction.RETRY, klass in INFRA_CLASSES) == (
        FailureClass.PLAN_DEFECT,
        False,
        False,
    )


def test_the_classifier_reads_the_log_of_the_check() -> None:
    assert classify_failure(FailureEvidence(log="ruff-check....Failed")) is FailureClass.LINT
    assert classify_failure(FailureEvidence(text="x", log="2 failed in 1s")) is FailureClass.TEST


def test_the_log_of_a_check_decides_no_cause_outside_the_code() -> None:
    """A test name with `timeout` in it is no timeout."""
    log = "FAILED tests/test_x.py::test_a_timed_out_call - AssertionError"

    assert classify_failure(FailureEvidence(check="tests", log=log)) is FailureClass.TEST


def test_the_classifier_is_pure_and_gives_the_same_class_for_the_same_evidence() -> None:
    evidence = FailureEvidence(text=EXCERPT_2747, exit_status=1, check="x")
    before = repr(evidence)

    assert [classify_failure(evidence) for _ in range(3)] == [FailureClass.PARSER] * 3
    assert repr(evidence) == before


def test_the_parser_wins_over_the_provider_for_the_http_error_of_ollama() -> None:
    assert classify_failure(FailureEvidence(text="ModelHTTPError: HTTP 400, body: x")) is (
        FailureClass.PROVIDER
    )
    assert classify_failure(FailureEvidence(text=EXCERPT_2747)) is FailureClass.PARSER


def test_a_signal_exit_status_beats_the_text() -> None:
    assert (
        classify_failure(FailureEvidence(text="ruff failed", exit_status=137)) is FailureClass.OOM
    )
    assert classify_failure(FailureEvidence(text="ruff failed", exit_status=1)) is FailureClass.LINT


# The message of the kubelet for the runner pod of #3648 that it evicted on 2026-11-16 (#5960).
EVICTED_HOME = 'Usage of EmptyDir volume "home" exceeds the limit "4Gi". '


def test_a_pod_evicted_for_a_volume_limit_is_limit_reached_and_not_oom() -> None:
    """The kubelet evicted the runner and killed it at the end of its grace period: exit status
    137, container reason `Error`, pod reason `Evicted` (#5960). More memory does not help."""
    evidence = FailureEvidence(
        exit_status=137, container_reason="Error", pod_reason="Evicted", pod_message=EVICTED_HOME
    )

    assert classify_failure(evidence) is FailureClass.LIMIT_REACHED


@pytest.mark.parametrize(
    "message",
    [
        'Container runner exceeded its local ephemeral storage limit "6Gi". ',
        "Pod ephemeral local storage usage exceeds the total limit of containers 6Gi. ",
    ],
    ids=["container-limit", "pod-limit"],
)
def test_a_pod_evicted_for_its_storage_limit_is_limit_reached(message: str) -> None:
    evidence = FailureEvidence(exit_status=137, pod_reason="Evicted", pod_message=message)

    assert classify_failure(evidence) is FailureClass.LIMIT_REACHED


def test_a_pod_evicted_for_a_node_low_on_a_resource_is_ci_infra() -> None:
    """The node, not a limit of the pod, ran short: another node or a later round can succeed."""
    message = (
        "The node was low on resource: ephemeral-storage. Threshold quantity: 10Gi, "
        "available: 9Gi. "
    )
    evidence = FailureEvidence(exit_status=137, pod_reason="Evicted", pod_message=message)

    assert classify_failure(evidence) is FailureClass.CI_INFRA


def test_exit_status_137_of_a_container_is_oom_only_when_its_reason_is_oom_killed() -> None:
    """A command of a step has no container reason, so its exit status 137 stays `oom`."""
    assert [
        classify_failure(FailureEvidence(exit_status=137, container_reason=reason))
        for reason in ("OOMKilled", "Error", "")
    ] == [FailureClass.OOM, FailureClass.CI_INFRA, FailureClass.OOM]


def test_each_class_has_exactly_one_default_action_in_one_table() -> None:
    assert set(ACTION_BY_CLASS) == set(FailureClass)
    assert all(isinstance(action, FailureAction) for action in ACTION_BY_CLASS.values())


def test_the_table_cannot_be_changed_at_run_time() -> None:
    with pytest.raises(TypeError, match="does not support item assignment"):
        ACTION_BY_CLASS[FailureClass.OOM] = FailureAction.RETRY  # type: ignore[index]


def test_every_action_has_a_text_for_the_comment() -> None:
    assert set(TEXTS.implement_failure_action_text) == {action.value for action in FailureAction}


def test_the_action_of_a_posted_failed_infra_plan_is_wait() -> None:
    assert action_for(FailureClass.INFRA_PLAN) is FailureAction.WAIT


def test_the_action_left_is_the_default_unless_the_job_took_it_already() -> None:
    assert action_for(FailureClass.OOM) is FailureAction.RAISE_LIMIT
    assert left_action(FailureClass.OOM, None) is FailureAction.RAISE_LIMIT
    assert left_action(FailureClass.TYPES, None) is FailureAction.REPAIR
    assert left_action(FailureClass.TYPES, FailureAction.REPAIR) is FailureAction.WAIT
    assert left_action(FailureClass.REFUSED_TOOL, None) is FailureAction.WAIT
    assert left_action(FailureClass.CONFLICT, None) is FailureAction.REPAIR
    assert left_action(FailureClass.CONFLICT, FailureAction.REPAIR) is FailureAction.WAIT


def test_the_lines_of_a_stop_name_the_class_the_action_taken_and_the_action_left() -> None:
    plain = failure_lines(FailureClass.PARSER)
    repaired = failure_lines(FailureClass.TEST, repair_rounds=3)

    assert plain.splitlines() == [
        "Failure class: `parser`.",
        "Action taken: none.",
        "Action left: `wait`: wait for a person.",
    ]
    assert repaired.splitlines() == [
        "Failure class: `test`.",
        "Action taken: `repair`, 3 fix round(s).",
        "Action left: `wait`: wait for a person.",
    ]


def test_failure_lines_names_amend_taken_and_wait_left() -> None:
    lines = failure_lines(FailureClass.PLAN_DEFECT, taken=FailureAction.AMEND)
    assert lines.splitlines() == [
        "Failure class: `plan_defect`.",
        "Action taken: `amend`.",
        "Action left: `wait`: wait for a person.",
    ]


SPENT_KEY_JOB_LOG = (
    "stage round: repo=example/app item=#7 step=plan\n"
    "The stage's model call timed out once; the call is sent again.\n"
    f"✗ Could not run the stage Job: {spend_limit_error(403, 'Key limit exceeded')}\n"
)


def test_the_log_of_a_stage_job_on_a_spent_key_is_spend_limit_and_waits_for_a_person() -> None:
    """The rule of a spent key comes before the timeout of an earlier line of the log (#6821)."""
    klass = classify_failure(FailureEvidence(text=SPENT_KEY_JOB_LOG))

    assert (klass, left_action(klass, None)) == (FailureClass("spend_limit"), FailureAction.WAIT)


@pytest.mark.parametrize(
    "text",
    [
        'OpenrouterException - {"error":{"message":"Key limit exceeded (total limit)."}}',
        "✗ Could not run the stage Job: The model refused the key (HTTP 403).",
    ],
    ids=["raw-provider-text", "refused-key"],
)
def test_a_text_with_no_spend_limit_error_is_not_spend_limit(text: str) -> None:
    assert classify_failure(FailureEvidence(text=text)) is not FailureClass("spend_limit")


class _CustomAIError(AIClientError):
    """A subclass that the table has no entry for."""


class _CustomGitError(GitOperationError):
    """A subclass that the table has no entry for."""


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (RoadmapItemChangedError("the item changed"), FailureClass.HEAD_MOVED),
        (StructuredOutputValidationError("no schema fits"), FailureClass.PARSER),
        (AIKeySpendLimitError("the key is spent"), FailureClass("spend_limit")),
        (
            AgentLimitReachedError("budget spent", limit="tool_calls_limit"),
            FailureClass.LIMIT_REACHED,
        ),
        (OutputTokenLimitError("the limit cut the reply"), FailureClass.OUTPUT_CAP),
        (AIClientError("the provider is down"), FailureClass.PROVIDER),
        (RoadmapStageError("a plan broke a rule"), FailureClass.PLAN_DEFECT),
        (GitHubOperationError("the write failed"), FailureClass.CI_INFRA),
        (GitOperationError("the push failed"), FailureClass.CI_INFRA),
        (ToolExecutionError("the tool failed"), FailureClass.CI_INFRA),
        (DevOpsCLIError("any other error"), FailureClass.CI_INFRA),
    ],
    ids=lambda value: type(value).__name__ if isinstance(value, Exception) else value.value,
)
def test_class_by_exception_gives_each_mapped_exception_its_class(
    exc: DevOpsCLIError, expected: FailureClass
) -> None:
    assert failure_module.failure_class_of(exc) is expected


def test_a_reply_the_output_limit_cut_is_no_infrastructure_cut() -> None:
    """The model gave a reply that the output token limit cut, so the class is no cut of the
    provider or the cluster, and the action asks for a higher limit, not a retry (#10865)."""
    klass = failure_module.failure_class_of(OutputTokenLimitError("cut", limit=131072))

    assert (klass, klass in INFRA_CLASSES, action_for(klass)) == (
        FailureClass.OUTPUT_CAP,
        False,
        FailureAction.RAISE_LIMIT,
    )


def test_class_by_exception_puts_a_type_before_each_parent_it_is_a_subclass_of() -> None:
    types = [exception_type for exception_type, _ in failure_module.CLASS_BY_EXCEPTION]

    for index, exception_type in enumerate(types):
        assert not any(
            issubclass(types[later], exception_type) for later in range(index + 1, len(types))
        )


def test_class_by_exception_ends_with_the_base_error_so_that_every_error_has_a_class() -> None:
    last_type, last_class = failure_module.CLASS_BY_EXCEPTION[-1]

    assert (last_type, last_class) == (DevOpsCLIError, FailureClass.CI_INFRA)


def test_class_by_exception_gives_a_subclass_with_no_entry_the_class_of_its_parent() -> None:
    assert (
        failure_module.failure_class_of(_CustomAIError("custom")),
        failure_module.failure_class_of(_CustomGitError("custom")),
    ) == (FailureClass.PROVIDER, FailureClass.CI_INFRA)


def test_class_by_exception_uses_only_classes_of_the_taxonomy_and_each_type_once() -> None:
    types = [exception_type for exception_type, _ in failure_module.CLASS_BY_EXCEPTION]

    assert (len(types), len(set(types))) == (len(types), len(types))
    assert {klass for _, klass in failure_module.CLASS_BY_EXCEPTION} <= set(FailureClass)


def test_retry_after_has_a_key_for_each_class_of_class_by_exception_and_the_stored_class() -> None:
    """`plan_unreadable` has no exception now (#8039), and records of earlier releases hold it."""
    assert set(failure_module.RETRY_AFTER) == {
        klass for _, klass in failure_module.CLASS_BY_EXCEPTION
    } | {FailureClass.PLAN_UNREADABLE}


def test_retry_after_gives_each_class_its_wait() -> None:
    expected = {
        FailureClass.PROVIDER: 1,
        FailureClass.PARSER: 6,
        FailureClass.PLAN_DEFECT: 1,
        FailureClass.CI_INFRA: 1,
        FailureClass.HEAD_MOVED: 0,
        FailureClass.LIMIT_REACHED: 1,
        FailureClass("spend_limit"): 1,
        FailureClass.NETWORK: 5 / 60,
        FailureClass.OUTPUT_CAP: 6,
    }
    if hasattr(FailureClass, "PLAN_UNREADABLE"):
        expected[getattr(FailureClass, "PLAN_UNREADABLE")] = 6
    assert {
        klass: wait.total_seconds() / 3600 for klass, wait in failure_module.RETRY_AFTER.items()
    } == expected


def test_retry_after_is_a_table_that_no_caller_can_change() -> None:
    with pytest.raises(TypeError, match="does not support item assignment"):
        failure_module.RETRY_AFTER[FailureClass.PROVIDER] = timedelta(0)  # type: ignore[index]


def test_the_urgent_classes_and_their_short_wait_are_the_three_classes() -> None:
    """A P0 or P1 item tries the three classes again in the next refine round (#9819)."""
    assert (
        failure_module.URGENT_RETRY_CLASSES,
        failure_module.URGENT_RETRY_AFTER,
    ) == (
        frozenset({FailureClass.PROVIDER, FailureClass.CI_INFRA, FailureClass.SPEND_LIMIT}),
        timedelta(minutes=5),
    )


@pytest.mark.parametrize(
    ("recorded", "priority", "wait"),
    [
        pytest.param("provider", "P0", timedelta(minutes=5), id="provider-p0"),
        pytest.param("ci_infra", "P1-High", timedelta(minutes=5), id="ci_infra-p1"),
        pytest.param("spend_limit", "P1-High", timedelta(minutes=5), id="spend_limit-p1"),
        pytest.param("parser", "P0", timedelta(hours=6), id="parser-p0"),
        pytest.param("plan_defect", "P0-Critical", timedelta(hours=1), id="plan_defect-p0"),
        pytest.param("provider", None, timedelta(hours=1), id="provider-with-no-priority"),
        pytest.param("provider", "P2-Medium", timedelta(hours=1), id="provider-p2"),
        pytest.param("ci_infra", "P3-Low", timedelta(hours=1), id="ci_infra-p3"),
        pytest.param(None, "P0", timedelta(minutes=5), id="no-class-waits-as-ci_infra"),
        pytest.param("not_a_class", "P1-High", timedelta(minutes=5), id="unknown-class"),
        pytest.param("head_moved", "P0", timedelta(0), id="head_moved-waits-no-time"),
    ],
)
def test_retry_after_gives_the_short_wait_to_an_urgent_item(
    recorded: str | None, priority: str | None, wait: timedelta
) -> None:
    """A P0 or P1 item waits 5 minutes for `provider`, `ci_infra` and `spend_limit`, and the wait
    of `RETRY_AFTER` for the other classes and with no Priority (#9819)."""
    assert failure_module.retry_after(recorded, priority=priority) == wait


def test_step_name_values_are_unique_one_word_strings() -> None:
    values = [step.value for step in failure_module.StepName]

    assert len(values) == len(set(values))
    assert all(value.isidentifier() and value == value.lower() for value in values)
