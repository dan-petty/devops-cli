"""The failure taxonomy of the implement job (#3065): which class a failure is in, and the one
action that the class takes by default.

A stop of the implement job holds one reason and the last error. Before this module a person chose
the recovery each time. `classify_failure` is a pure function: it reads the exit status, the error
text, the refusal of a tool, the name of the check, the log of the check and, for a runner Job
that ended, the status of its pod, and returns one `FailureClass`. It reads no file, makes no request and changes no state. It never reads the last
message of the agent, which is a claim that no check verified (#3476). `ACTION_BY_CLASS` is the one
table of defaults: each class has exactly one `FailureAction`.

**Typed classes.** A stop site that knows its cause passes the class itself: `no_change_in_fix`
(a run of the agent with no commit) and `limit_reached` (a spent usage limit) come from the
agent run; no rule below makes them, except the rule of an evicted pod, which gives
`limit_reached` (#5960). A structured reply that the output token limit cut gives `output_cap`
by its error type (#10865). An error of the workspace that ends the run of the agent gives
`ci_infra` (#11240). No stop site gives `tests_lost`, `head_moved`, `outside_plan` or
`git_config`: a record of an earlier Job can hold one. A command of the implement
job that the process runner refuses (`SecurityError`) gives `refused_tool`, which a rule below also
reads from the text. A pull request title or body that breaks a form rule two times gives
`refused_reply` (#3599). The refine round passes `form_check` for a proposal that fails a form
check (#6327), which no rule below makes: the round reads the failed parts of its proposal.
The watch row passes `verdict_mismatch` for a draft whose verdict label is not the label of the
recorded verdict of its reviews (#11646).
The rules are the fallback for a stop whose cause has no class of its own.

**Order of the rules.** The first rule that matches wins, and the order goes from the cause that is
most sure to the one that is least sure:

1. The status of a pod that the kubelet evicted (#5960): a volume or a container over its storage
   limit is `limit_reached`, and a node low on a resource is `ci_infra`.
2. An exit status that a signal gives: 137 is `oom`, and 124 and 143 are `timeout`. A container
   that has a reason gives 137 only for the reason `OOMKilled`: the kubelet kills a container
   that ignores SIGTERM with the same signal, and its reason is `Error`.
3. A refusal of a tool is `refused_tool`.
4. The text, for the causes outside the code of the item: `spend_limit` (the error of a provider
   key that reached its spend limit, which the provider itself names, #6821), `oom`, `timeout`,
   `read_only_path`, `conflict`, `parser` (before `provider`, as a provider that cannot parse the
   call answers with an HTTP error too), `ci_infra` for a thread or process start that the host
   refused to a local command (before `provider`, as its text holds `temporarily unavailable`,
   #8036), `provider`, `refused_tool`.
5. The text, then the log of the check, for the checks of the item: `types`, `lint`, `test`.
6. `premise_false` and `plan_defect`, from the text.
7. The name of the check, for a check whose log shows no sign of its class.
8. Anything else is `ci_infra`, whose default action is one retry. A failure that matches no rule
   must not stop the item for good, and the class list is fixed.

**What the job does with a class.** The default action is the action that remains for the item. The
job takes no action by itself, except the repair rounds of its agent
(`roadmap.implement.repair_rounds`): a stop for a class whose default action is `repair`, after
those rounds, has taken `repair`. `left_action` gives the action that remains after that.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Mapping
from datetime import timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Final, NamedTuple

from devops_cli.ai.client.models import (
    AgentLimitReachedError,
    AIClientError,
    AICredentialsError,
    AIKeySpendLimitError,
    OutputTokenLimitError,
    StructuredOutputValidationError,
)
from devops_cli.config.constants import (
    CONST_EXIT_TEMPFAIL,
    CONST_FAIL_TO_PASS_CHECK_NAME,
    CONST_K8S_REASON_EVICTED,
    CONST_K8S_REASON_OOM_KILLED,
    CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN,
    CONST_ROADMAP_URGENT_PRIORITIES,
)
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubOperationError,
    GitHubRateLimitError,
    GitHubUnreadError,
    GitNetworkError,
    GitOperationError,
    RoadmapItemChangedError,
    RoadmapStageError,
    ToolExecutionError,
)
from devops_cli.lang import ERRORS, MESSAGES


class FailureClass(StrEnum):
    """The class of a failure. The value is the label of the metric and the word in the comment."""

    PROVIDER = "provider"
    PARSER = "parser"
    TEST = "test"
    LINT = "lint"
    TYPES = "types"
    PLAN_DEFECT = "plan_defect"
    PREMISE_FALSE = "premise_false"
    OOM = "oom"
    TIMEOUT = "timeout"
    REFUSED_TOOL = "refused_tool"
    REFUSED_REPLY = "refused_reply"
    CONFLICT = "conflict"
    CI_INFRA = "ci_infra"
    NO_CHANGE_IN_FIX = "no_change_in_fix"
    TESTS_LOST = "tests_lost"
    HEAD_MOVED = "head_moved"
    OUTPUT_CAP = "output_cap"
    READ_ONLY_PATH = "read_only_path"
    LIMIT_REACHED = "limit_reached"
    OUTSIDE_PLAN = "outside_plan"
    GIT_CONFIG = "git_config"
    PLAN_UNREADABLE = (
        "plan_unreadable"  # No code raises it now; records of earlier releases hold it.
    )
    FORM_CHECK = "form_check"
    SPEND_LIMIT = "spend_limit"
    INFRA_PLAN_PUBLISH = "infra_plan_publish"
    INFRA_PLAN = "infra_plan"
    NETWORK = "network"
    UNSCHEDULABLE = "unschedulable"
    JOB_START_FAILED = "job_start_failed"
    VERDICT_MISMATCH = "verdict_mismatch"


class StepName(StrEnum):
    """The step of a job that failed. The stage job records `plan` and `apply` with the class of
    the failure (#4056), refine records `investigate` (the model call that reads the item), and
    intake records `place` (the write of a candidate to the roadmap) (#4061), and consolidate
    records `judge` (the proposal and the refutation of one shortlist) (#3740). `select` is a
    label of the step seconds of the stage job (#4066). `publish` is a label of the step seconds of the implement
    job (#4067). A job that records or times a step adds a member here."""

    PLAN = "plan"
    APPLY = "apply"
    INVESTIGATE = "investigate"
    PLACE = "place"
    SELECT = "select"
    PUBLISH = "publish"
    JUDGE = "judge"
    READ = "read"
    PARSE = "parse"
    EMBED = "embed"
    NEIGHBOUR = "neighbour"
    MODEL = "model"
    WRITE = "write"
    CHANGES = "changes"
    NEWEST_ISSUE = "newest_issue"
    COMMENT_STAMPS = "comment_stamps"
    LISTING = "listing"


class FailureAction(StrEnum):
    """What can be done with a failure: retry the run, repair the code, amend the plan, return the
    item, raise a limit, or wait for a person."""

    RETRY = "retry"
    REPAIR = "repair"
    AMEND = "amend"
    RETURN = "return"
    RAISE_LIMIT = "raise_limit"
    WAIT = "wait"


# The one table of defaults: one action for each class. A test holds that no class is missing.
ACTION_BY_CLASS: Final[Mapping[FailureClass, FailureAction]] = MappingProxyType(
    {
        FailureClass.PROVIDER: FailureAction.RETRY,
        FailureClass.PARSER: FailureAction.WAIT,
        FailureClass.TEST: FailureAction.REPAIR,
        FailureClass.LINT: FailureAction.REPAIR,
        FailureClass.TYPES: FailureAction.REPAIR,
        FailureClass.PLAN_DEFECT: FailureAction.AMEND,
        FailureClass.PREMISE_FALSE: FailureAction.RETURN,
        FailureClass.OOM: FailureAction.RAISE_LIMIT,
        FailureClass.TIMEOUT: FailureAction.RETRY,
        FailureClass.REFUSED_TOOL: FailureAction.WAIT,
        FailureClass.REFUSED_REPLY: FailureAction.WAIT,
        FailureClass.CONFLICT: FailureAction.REPAIR,
        FailureClass.CI_INFRA: FailureAction.RETRY,
        FailureClass.NO_CHANGE_IN_FIX: FailureAction.WAIT,
        FailureClass.TESTS_LOST: FailureAction.WAIT,
        FailureClass.HEAD_MOVED: FailureAction.RETRY,
        FailureClass.OUTPUT_CAP: FailureAction.RAISE_LIMIT,
        FailureClass.READ_ONLY_PATH: FailureAction.WAIT,
        FailureClass.LIMIT_REACHED: FailureAction.RAISE_LIMIT,
        FailureClass.OUTSIDE_PLAN: FailureAction.WAIT,
        FailureClass.GIT_CONFIG: FailureAction.WAIT,
        FailureClass.PLAN_UNREADABLE: FailureAction.WAIT,
        FailureClass.FORM_CHECK: FailureAction.RETRY,
        FailureClass.SPEND_LIMIT: FailureAction.WAIT,
        FailureClass.INFRA_PLAN_PUBLISH: FailureAction.WAIT,
        FailureClass.INFRA_PLAN: FailureAction.WAIT,
        FailureClass.NETWORK: FailureAction.RETRY,
        FailureClass.UNSCHEDULABLE: FailureAction.RETRY,
        FailureClass.JOB_START_FAILED: FailureAction.RETRY,
        FailureClass.VERDICT_MISMATCH: FailureAction.WAIT,
    }
)


# The class of an exception, read by `isinstance` from the first entry that matches (#4056). The
# order is the order of the match: a type comes before each parent that it is a subclass of, and
# `DevOpsCLIError` is last, so every error of the project has a class. An item that changed while
# the job worked is `head_moved`: the next round reads it again and no person must act. A provider
# key that reached its spend limit is `spend_limit`: only a person can raise the limit (#6821). A
# structured reply that the output token limit cut is `output_cap`: the model answered, so it is no
# cut of the provider (#10865).
CLASS_BY_EXCEPTION: Final[tuple[tuple[type[DevOpsCLIError], FailureClass], ...]] = (
    (RoadmapItemChangedError, FailureClass.HEAD_MOVED),
    (StructuredOutputValidationError, FailureClass.PARSER),
    (AIKeySpendLimitError, FailureClass.SPEND_LIMIT),
    (AgentLimitReachedError, FailureClass.LIMIT_REACHED),
    (OutputTokenLimitError, FailureClass.OUTPUT_CAP),
    (AIClientError, FailureClass.PROVIDER),
    (RoadmapStageError, FailureClass.PLAN_DEFECT),
    (GitNetworkError, FailureClass.NETWORK),
    (GitHubOperationError, FailureClass.CI_INFRA),
    (GitOperationError, FailureClass.CI_INFRA),
    (ToolExecutionError, FailureClass.CI_INFRA),
    (DevOpsCLIError, FailureClass.CI_INFRA),
)


# The wait of a failed stage item before the stage job takes it again, for each class that
# `CLASS_BY_EXCEPTION` gives (#4060). A provider or an infrastructure error is often short, so it
# waits 1 hour. A refused plan waits 1 hour too (#4802): the stage row runs every 37 minutes by
# default (`roadmap.stage.interval_minutes`, #5470), so the item skips one round or more, and the
# return to New after `roadmap.stage.plan_defect_limit` refused plans limits its attempts. A
# parser error waits 6 hours, as one fixed wait did before. A spent provider key waits 1 hour: a
# probe costs one refused call, and the first probe after a person raised the limit works.
# A reply that the output token limit cut waits 6 hours, as a parser error does: the job asked for
# the reply 2 times (#10902), and each cut reply costs its tokens up to the limit (#10865).
# An item that changed while the job worked waits for no time: the next round reads it again.
RETRY_AFTER: Final[Mapping[FailureClass, timedelta]] = MappingProxyType(
    {
        FailureClass.PROVIDER: timedelta(hours=1),
        FailureClass.PARSER: timedelta(hours=6),
        FailureClass.PLAN_DEFECT: timedelta(hours=1),
        FailureClass.CI_INFRA: timedelta(hours=1),
        FailureClass.HEAD_MOVED: timedelta(0),
        FailureClass.LIMIT_REACHED: timedelta(hours=1),
        FailureClass.PLAN_UNREADABLE: timedelta(hours=6),
        FailureClass.SPEND_LIMIT: timedelta(hours=1),
        FailureClass.NETWORK: timedelta(minutes=5),
        FailureClass.OUTPUT_CAP: timedelta(hours=6),
    }
)


# The classes whose wait of an urgent item is short (#9819). A provider or an infrastructure error
# is often short, and a spent provider key stays spent until a person raises the limit, so the
# retry of the class costs one call and the next round reads the answer. The wait of 5 minutes is
# shorter than the interval of the refine row (7 minutes by default), so the next round takes the
# item. `parser` and `plan_defect` keep the wait of `RETRY_AFTER`: a reply that never validates
# needs a new prompt rather than a new try, and the plan-defect wait guards the return to New.
URGENT_RETRY_CLASSES: Final[frozenset[FailureClass]] = frozenset(
    {FailureClass.PROVIDER, FailureClass.CI_INFRA, FailureClass.SPEND_LIMIT}
)
URGENT_RETRY_AFTER: Final[timedelta] = timedelta(minutes=5)


def retry_after(recorded: str | None, priority: str | None = None) -> timedelta:
    """The wait for the class `recorded`, a value as the stage record holds it, and for the
    Priority `priority` of the item. A record with no class (written before #4056), or with a value
    that is no class that has a wait, waits as `ci_infra`, so a stale record never stops an item
    for good and never raises. An item of `CONST_ROADMAP_URGENT_PRIORITIES` waits
    `URGENT_RETRY_AFTER` for a class of `URGENT_RETRY_CLASSES` (#9819)."""
    try:
        klass = FailureClass(recorded or "")
    except ValueError:
        klass = FailureClass.CI_INFRA
    if klass not in RETRY_AFTER:
        klass = FailureClass.CI_INFRA
    if priority in CONST_ROADMAP_URGENT_PRIORITIES and klass in URGENT_RETRY_CLASSES:
        return URGENT_RETRY_AFTER
    return RETRY_AFTER[klass]


def failure_class_of(exc: DevOpsCLIError) -> FailureClass:
    """The class of `exc`, from the first entry of `CLASS_BY_EXCEPTION` that it is an instance of.
    An outage of GitHub that stayed after the retries is `network`, as a git call that failed on the
    network is (#12219). Pure: it reads the type and `is_outage`, never the text."""
    if isinstance(exc, GitHubUnreadError) and exc.is_outage:
        return FailureClass.NETWORK
    return next(
        klass for exception_type, klass in CLASS_BY_EXCEPTION if isinstance(exc, exception_type)
    )


# The HTTP statuses with which a provider refuses the request itself: it is malformed, too large or
# not allowed as content. The same request gets the same answer.
_REFUSED_REQUEST_STATUSES: Final[frozenset[int]] = frozenset({400, 413, 422})


def is_refused_request(exc: BaseException) -> bool:
    """Whether a provider refused the model request itself, so the same item fails on each try
    (#11368). A refused key and a spent budget are no such fault, whatever the status: the gateway
    answers a spent budget with 422 or 400, and the item runs after the reset."""
    return (
        isinstance(exc, AIClientError)
        and not isinstance(exc, AICredentialsError)
        and exc.status in _REFUSED_REQUEST_STATUSES
    )


def is_transient_fault(exc: BaseException) -> bool:
    """Whether the same step can succeed on a later try with no change of the item, the code or the
    settings (#11368): a rate limit, a failed model call that is no `is_refused_request`, a fault of
    the network or of a server, or an error whose exit code is `CONST_EXIT_TEMPFAIL`. Pure: it reads
    the type and the exit code, and never the text, which can hold the title of an issue."""
    if isinstance(
        exc,
        (
            ConnectionError,
            TimeoutError,
            subprocess.TimeoutExpired,
            GitHubRateLimitError,
            GitHubUnreadError,
        ),
    ):
        return True
    if not isinstance(exc, DevOpsCLIError) or is_refused_request(exc):
        return False
    return exc.exit_code == CONST_EXIT_TEMPFAIL or failure_class_of(exc) in (
        FailureClass.PROVIDER,
        FailureClass.NETWORK,
    )


class FailureEvidence(NamedTuple):
    """What the classifier reads: the error text, the exit status of the command that failed, the
    text of the refusal of a tool, the name of the check that failed, and the log of that check.
    For the pod of a runner Job that ended, it also reads the reason of the terminated container
    (such as `OOMKilled` or `Error`), and the reason and the message of the pod (such as `Evicted`
    and the message of the kubelet, #5960). A command of a step has no container and no pod.
    `result` and `tokens` are what a reported Job left in the record of its item: the result, empty
    when it recorded none, and the tokens that it added. They are None when the caller reports no
    Job (#11389).
    Each other field is empty or None when the failure has none. The last message of the agent is no
    evidence: it is a claim that no check verified (#3476)."""

    text: str = ""
    exit_status: int | None = None
    refusal: str = ""
    check: str = ""
    log: str = ""
    container_reason: str = ""
    pod_reason: str = ""
    pod_message: str = ""
    result: str | None = None
    tokens: int | None = None


# The signals of the kernel and of the Job controller: SIGKILL of a pod that went over its memory
# limit, `timeout(1)`, and SIGTERM of a Job that went over its active deadline.
_EXIT_STATUS: Final[Mapping[int, FailureClass]] = MappingProxyType(
    {137: FailureClass.OOM, 124: FailureClass.TIMEOUT, 143: FailureClass.TIMEOUT}
)

_FLAGS = re.IGNORECASE | re.MULTILINE
_KILL_EXIT_STATUS: Final[int] = 137

# The messages of the kubelet for a pod that went over a storage limit of its own: an `emptyDir`
# volume over its `sizeLimit`, a container over its `ephemeral-storage` limit, and a pod over the
# sum of the limits of its containers (`pkg/kubelet/eviction`). A pod that the kubelet evicts for
# a node low on a resource is not over its own limit, so it is `ci_infra`.
_OWN_STORAGE_LIMIT: Final[re.Pattern[str]] = re.compile(
    r"Usage of EmptyDir volume .* exceeds the limit"
    r"|exceeded its local ephemeral storage limit"
    r"|ephemeral local storage usage exceeds the total limit",
    _FLAGS,
)


def _text_around(template: str, *fields: str) -> str:
    """A pattern for the text of `template`, with `.*` for each of `fields` and the text between
    the fields kept as it is. The rule then follows the message and cannot drift from it."""
    pattern = re.escape(template)
    for name in fields:
        pattern = pattern.replace(re.escape(f"{{{name}}}"), ".*", 1)
    return pattern


# The error of a provider key that reached its spend limit (#6821), from its message, so the rule
# cannot drift from it. The raw text of the provider is no rule: the log of an implement Job can
# hold it in a test or a plan.
_SPEND_LIMIT: Final[str] = (
    rf"{_text_around(ERRORS.ai.provider_key_spend_limit, 'status')}"
    rf"|{re.escape(ERRORS.ai.gateway_budget_spend_limit)}"
)


# A thread or process start that the host refused for a local command (#8036). Git and Python word
# it in several ways, and the words `Resource temporarily unavailable` of the refusal also match
# the provider rule, so this rule comes before it. It names the wordings and not those bare words:
# a model provider fault that holds them keeps the class `provider`.
_LOCAL_START_FAILURE: Final[str] = (
    r"unable to create (threaded lstat|thread)|cannot fork|fork failed"
    r"|can't (spawn worker|start new) thread|pthread_create"
)


def _rule(klass: FailureClass, pattern: str) -> tuple[FailureClass, re.Pattern[str]]:
    return klass, re.compile(pattern, _FLAGS)


# Rules for the causes outside the code of the item. The parser comes before the provider: an
# Ollama that cannot parse a tool call answers an HTTP 400 (#2747). pydantic-ai 2.71 names the class
# of an HTTP error by the category of its status, such as `ModelRequestRejectedError` for a 400 or
# `ModelNotFoundError` for a 404, so the provider rule takes such a class with its status (#5098).
# `ModelContextWindowExceededError` and `ModelQuotaExceededError` had their names before, and keep
# the class they had.
_CAUSE_RULES: Final[tuple[tuple[FailureClass, re.Pattern[str]], ...]] = (
    _rule(FailureClass.SPEND_LIMIT, _SPEND_LIMIT),
    _rule(
        FailureClass.OOM,
        r"OOMKilled|out of memory|MemoryError|Cannot allocate memory|memory cgroup|Killed process"
        r"|exited with status 137",
    ),
    _rule(
        FailureClass.TIMEOUT,
        r"ran out of time|timed out|TimeoutExpired|did not finish in \d+|no complete reply in"
        r"|deadline ?exceeded",
    ),
    # A command wrote to a path that the Job mounts read-only (`EROFS`, errno 30). A new attempt
    # or a new image writes to the same path, so only a change of the Job mounts fixes the cause
    # (#3484).
    _rule(FailureClass.READ_ONLY_PATH, r"Read-only file system|\bEROFS\b"),
    _rule(
        FailureClass.CONFLICT,
        r"merge conflict|CONFLICT \(|rebase onto the default branch stopped|non-fast-forward",
    ),
    _rule(
        FailureClass.PARSER,
        r"Ollama_chatException|unexpected response from Ollama|tool call pars|failed to parse"
        r"|could not parse|JSONDecodeError|invalid (tool call|JSON)|output validation",
    ),
    # A host that refused a thread or process start to a local command is an infrastructure fault,
    # and no model provider failed (#8036).
    _rule(FailureClass.CI_INFRA, _LOCAL_START_FAILURE),
    _rule(
        FailureClass.PROVIDER,
        r"ModelHTTPError|Model(?!ContextWindowExceeded|QuotaExceeded)\w*Error: HTTP \d{3}"
        r"|HTTP (429|5\d\d)|rate.?limit|ConnectionError"
        r"|Connection (refused|reset|aborted)|APIConnectionError|ServiceUnavailable|overloaded"
        r"|Bad Gateway|temporarily unavailable|AIClientError|ModelAPIError",
    ),
    # A tool that came back as a retry more often than the bound, or a shell that refused a
    # command (#2735).
    _rule(FailureClass.REFUSED_TOOL, r"exceeded max retries|refused by (the )?policy"),
)

# The line of an error of the CLI with its code, as `main.py` writes it for an exception of no
# `DevOpsCLIError` class that escaped a command. A `DevOpsCLIError` writes its message with no code,
# so it does not match. The code is in capitals, so the pattern ignores no case.
_CLI_ERROR_LINE: Final[re.Pattern[str]] = re.compile(r"^✗ [A-Z][A-Z0-9_]*: ", re.MULTILINE)

# Rules for the checks of the item. The log of a check names its tool.
_CHECK_RULES: Final[tuple[tuple[FailureClass, re.Pattern[str]], ...]] = (
    _rule(
        FailureClass.TYPES,
        r"\bmypy\b|\bpyright\b|^\S+:\d+(:\d+)?: error: .*\[[a-z][a-z-]*\]\s*$",
    ),
    _rule(
        FailureClass.LINT,
        r"\bruff\b|\bbandit\b|ast-grep|\bpre-commit\b|would reformat|\bflake8\b|\bactionlint\b"
        r"|\bzizmor\b|hooks of the stage|^\S+:\d+:\d+: [A-Z]+\d+ ",
    ),
    _rule(
        FailureClass.TEST,
        r"\bpytest\b|^FAILED\b|AssertionError|\d+ failed\b|tests? failed",
    ),
)

_PREMISE = re.compile(
    r"premise (is|was) false|premise does not hold|cannot be built as written"
    r"|already (deleted|removed|fixed|implemented)|does not exist in the current codebase",
    _FLAGS,
)
# The plan cannot be run as written: a task of the change is not ticked at the end of a run. An
# open finding of the stage review is the same class (#3264). So is a workflow file that `publish`
# refuses: implement waits for the merge of a plan that names one, so the merged plan does not name
# a file that the change needs, and a retry meets the same refusal (#9265).
_PLAN = re.compile(
    r"of tasks\.md are not ticked|open finding|workflow file that the plan does not name", _FLAGS
)

# The name of a check, when its log shows no sign of its class. The infra names come first:
# "Test Job Duration" is not a test.
_CHECK_NAMES: Final[tuple[tuple[FailureClass, re.Pattern[str]], ...]] = (
    _rule(FailureClass.CI_INFRA, r"image|duration|devcontainer|build|setup|install"),
    _rule(FailureClass.TYPES, r"type|mypy"),
    _rule(FailureClass.TEST, rf"test|coverage|pytest|{re.escape(CONST_FAIL_TO_PASS_CHECK_NAME)}"),
    _rule(
        FailureClass.LINT,
        r"lint|ruff|format|static|bandit|security|pre-push|pre-commit|actionlint|openspec|docs",
    ),
)


def _first(
    rules: tuple[tuple[FailureClass, re.Pattern[str]], ...], text: str
) -> FailureClass | None:
    return next((klass for klass, pattern in rules if pattern.search(text)), None)


def _evicted(evidence: FailureEvidence) -> FailureClass | None:
    """The class of a pod that the kubelet evicted, or None for a pod that it did not evict."""
    if evidence.pod_reason != CONST_K8S_REASON_EVICTED:
        return None
    if _OWN_STORAGE_LIMIT.search(evidence.pod_message):
        return FailureClass.LIMIT_REACHED
    return FailureClass.CI_INFRA


def _by_signal(evidence: FailureEvidence) -> FailureClass | None:
    """The class of a signal exit status. A container that has a reason other than `OOMKilled`
    was not killed for its memory, so its exit status 137 gives no class."""
    if not evidence.exit_status:
        return None
    killed_not_for_memory = evidence.container_reason not in {"", CONST_K8S_REASON_OOM_KILLED}
    if evidence.exit_status == _KILL_EXIT_STATUS and killed_not_for_memory:
        return None
    return _EXIT_STATUS.get(evidence.exit_status)


def _start_failed(evidence: FailureEvidence) -> FailureClass | None:
    """The class of a Job that ended with an error line of the CLI and recorded no result and no
    token, or None. No check of the item ran in such a Job, so the names of the check tools in its
    log give no class (#11389)."""
    recorded_nothing = evidence.result == "" and evidence.tokens == 0
    if recorded_nothing and _CLI_ERROR_LINE.search(evidence.text):
        return FailureClass.JOB_START_FAILED
    return None


def classify_failure(evidence: FailureEvidence) -> FailureClass:
    """The class of the failure that `evidence` shows. Pure: the same evidence gives the same
    class, and nothing is read or written. The end of the pod goes first, then a refusal, then the
    causes outside the code of the item, then a Job that failed at its start, then the checks. A
    failure that matches no rule is `ci_infra`."""
    by_pod = _evicted(evidence) or _by_signal(evidence)
    if by_pod is not None:
        return by_pod
    if evidence.refusal.strip():
        return FailureClass.REFUSED_TOOL
    found = (
        _first(_CAUSE_RULES, evidence.text)
        or _start_failed(evidence)
        or _first(_CHECK_RULES, evidence.text)
        or _first(_CHECK_RULES, evidence.log)
    )
    if found is not None:
        return found
    if _PREMISE.search(evidence.text):
        return FailureClass.PREMISE_FALSE
    if _PLAN.search(evidence.text):
        return FailureClass.PLAN_DEFECT
    return _first(_CHECK_NAMES, evidence.check) or FailureClass.CI_INFRA


def action_for(klass: FailureClass) -> FailureAction:
    """The default action of `klass`."""
    return ACTION_BY_CLASS[klass]


def left_action(klass: FailureClass, taken: FailureAction | None) -> FailureAction:
    """The action that remains for an item that stopped with a failure of `klass`: the default
    action of the class, or `wait` when the job took that action already and the failure stayed."""
    default = ACTION_BY_CLASS[klass]
    return FailureAction.WAIT if taken is default else default


def failure_lines(
    klass: FailureClass,
    *,
    repair_rounds: int = 0,
    taken: FailureAction | None = None,
    left: FailureAction | None = None,
) -> str:
    """The three lines of a stop comment: the class, the action taken and the action left. The job
    has taken `repair` when it ran `repair_rounds` repair rounds, `amend` when it applied an
    amendment, and no action else."""
    texts = MESSAGES.roadmap
    if taken is None and repair_rounds > 0:
        taken = FailureAction.REPAIR
    if left is None:
        left = left_action(klass, taken)
    if taken is FailureAction.REPAIR:
        taken_text = texts.implement_failure_taken_repair.format(rounds=repair_rounds)
    elif taken is not None:
        taken_text = f"`{taken.value}`"
    else:
        taken_text = texts.implement_failure_taken_none
    return texts.implement_failure_lines.format(
        failure_class=klass.value,
        taken=taken_text,
        left=texts.implement_failure_action_text[left.value],
    )


FAILURE_CLASS_VALUES: Final[frozenset[str]] = frozenset(klass.value for klass in FailureClass)
# Matcher for the label `class` and its value: `class="oom"` or `class=~"oom|timeout"`.
_CLASS_MATCHER = re.compile(r'\bclass\s*(?:=~|!~|=|!=)\s*"([^"]*)"')


def failure_class_values(expression: str) -> list[str]:
    """Return failure-class values matched on `devops_cli_service_implement_failures_total` or on
    `devops_cli_service_job_suspended`."""
    from devops_cli.config.constants import (
        CONST_SERVICE_METRIC_IMPLEMENT_FAILURES,
        CONST_SERVICE_METRIC_JOB_SUSPENDED,
    )

    if (
        CONST_SERVICE_METRIC_IMPLEMENT_FAILURES not in expression
        and CONST_SERVICE_METRIC_JOB_SUSPENDED not in expression
    ):
        return []
    return [
        part for found in _CLASS_MATCHER.findall(expression) for part in found.split("|") if part
    ]


def first_violations(exc: StructuredOutputValidationError) -> str:
    """The text of at most `CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN` violations of `exc`: the
    schema path, the type and the message of each, or "" when `exc` holds none. `ViolationText`
    masks and cuts each text when it makes it, so the text holds no value of the reply (#4269).
    The stage job and refine (#9113) log it."""
    lines = [
        MESSAGES.roadmap.stage_violation_line.format(
            loc=detail.loc, type=detail.type, message=detail.message
        )
        for detail in exc.violation_texts[:CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN]
    ]
    if not lines:
        return ""
    return MESSAGES.roadmap.stage_violations_first.format(
        lines=MESSAGES.roadmap.stage_violation_separator.join(lines)
    )


def violation_summary(exc: StructuredOutputValidationError) -> str:
    """The text of a schema failure for a failure line or a log: the count of violations, the stop
    reason and the first violations (`first_violations`)."""
    text = MESSAGES.roadmap.stage_violations.format(count=exc.violations)
    if exc.stop_reason:
        text += MESSAGES.roadmap.stage_violations_stop.format(reason=exc.stop_reason)
    return text + first_violations(exc)


__all__ = [
    "ACTION_BY_CLASS",
    "CLASS_BY_EXCEPTION",
    "FAILURE_CLASS_VALUES",
    "FailureAction",
    "FailureClass",
    "FailureEvidence",
    "StepName",
    "action_for",
    "classify_failure",
    "failure_class_of",
    "failure_class_values",
    "failure_lines",
    "first_violations",
    "is_refused_request",
    "is_transient_fault",
    "left_action",
    "violation_summary",
]
