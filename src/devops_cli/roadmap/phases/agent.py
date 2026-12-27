"""The agent of the agent phase of implement and fix-checks (#8040): one stock `Coder` run in a
checkout of the issue branch, then the hooks of the repository.

1. The run names what the repository lacks (`repository_warnings`): a hook configuration, a
   `Makefile` or a standard target. A warning goes to the log, to the agent and to the pull request,
   and it stops nothing.
2. With `install_hooks`, `pre-commit install` puts the git hooks of the checkout in place, of the
   types that the repository names in `default_install_hook_types`, so a commit of the agent runs
   them. git gives its token to a hook that it starts, so only a process that holds no GitHub
   credential asks for this: the agent container of a runner Job.
3. One agent, stock `Coder` with the repository context and the skills of `.agents/skills`, does
   the task of the message under the usage limits of `roadmap.implement`. The log holds one line for
   each tool call, so the Service sees that the Job makes progress.
4. A change that no commit holds gets one follow-up turn. Then the hooks of the `pre-commit` and
   `pre-push` stages run from `base` to `HEAD` with the configuration of the default branch. An edit
   of the file in the checkout turns no hook off. The copy that the run reads is in the scratch home
   of the agent, and the shell of the agent runs as the same user, so it can write that copy too:
   this check is advisory, and the checks of the pull request are the authority. A failed hook goes
   back into the same conversation, at most `roadmap.implement.repair_rounds` times.

These hooks are the only check of the Job on the work. The checks of the pull request are the
authority. A run that ends with no commit, or with a failed hook, gives its reason and the last
message of the agent, and its caller publishes nothing of it. The shell is no security boundary:
the runner pod is the sandbox.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import tempfile
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from platformdirs import user_cache_dir
from pydantic import BaseModel, ConfigDict
from pydantic_ai import Agent, capture_run_messages
from pydantic_ai.capabilities import (
    Hooks,
    LocalWorkspace,
)
from pydantic_ai.exceptions import (
    ModelAPIError,
    RunTimedOut,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RunUsage, UsageLimits
from pydantic_ai.workspaces import WorkspaceError

from devops_cli.ai.agents.step_traces import StepTraces
from devops_cli.ai.client.models import AICredentialsError
from devops_cli.ai.client.style_request import with_style_request
from devops_cli.ai.models.task_window import TaskWindowModel
from devops_cli.ai.task_loader import load_task_prompt
from devops_cli.config.commands import BIN_PRE_COMMIT
from devops_cli.config.constants import (
    CONST_PRE_COMMIT_COMMIT_STAGE,
    CONST_PRE_COMMIT_CONFIG_FILENAME,
    CONST_PRE_COMMIT_HOME_DIR,
    CONST_PRE_COMMIT_HOME_ENV,
    CONST_PRE_COMMIT_PRE_PUSH_STAGE,
    CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS,
    CONST_ROADMAP_IMPLEMENT_MAKE_TARGETS,
    CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE,
)
from devops_cli.config.settings import RoadmapImplementConfig, load_settings
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import resolve_data_path
from devops_cli.exceptions import (
    DevOpsCLIError,
    GitHubUnauthenticatedError,
    SecurityError,
    ServiceStoppingError,
)
from devops_cli.lang import MESSAGES
from devops_cli.output import print_muted
from devops_cli.roadmap.agent_run import (
    ToolErrorClass,
    ToolOutcome,
    bounded_text,
    drain_events,
    model_call_error,
    record_run_spend,
)
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.failure import FailureClass, FailureEvidence, classify_failure
from devops_cli.roadmap.implement.implement_usage_ledger import ImplementUsageLedger
from devops_cli.security.sanitizer import mask_secrets

logger = logging.getLogger(__name__)

_OPERATION: Final[str] = "roadmap.phases.agent"
_PROMPT: Final[str] = "roadmap_implement.md"
_SKILLS_DIR: Final[str] = ".agents/skills"
_MAKEFILE: Final[str] = "Makefile"
# The names before the colon of a rule line of a Makefile. An assignment (`:=`) is no rule.
_RULE_LINE: Final[re.Pattern[str]] = re.compile(r"^(?P<names>[^\t#=:][^#=:]*)::?(?![:=])", re.M)
# The metadata lines of one failed hook block of a pre-commit run, directly below its `Failed`
# status line. The output of a hook comes after them, so a `- hook id:` line inside that output
# gives no name.
_FAILED_HOOK: Final[re.Pattern[str]] = re.compile(
    r"^.*\.Failed\n- hook id: (?P<id>.+)\n(?:- duration: .+\n)?"
    r"(?:- exit code: (?P<code>-?\d+)|- files were modified by this hook)$",
    re.M,
)
_STAGES: Final[tuple[str, ...]] = (CONST_PRE_COMMIT_COMMIT_STAGE, CONST_PRE_COMMIT_PRE_PUSH_STAGE)
# The exit status of a command that ran out of time, as the `timeout` program reports it.
_TIMED_OUT: Final[int] = 124
# The variables that the pod of the agent sets for the tools of its shell: the CPU limit of the
# container, so that a parallel test run starts no more workers than that (#2806), and the proxy
# that is its one path to a public host, with the names that go direct (#11328).
_PASSED_VARIABLES: Final[tuple[str, ...]] = (
    "PYTEST_XDIST_AUTO_NUM_WORKERS",
    "HTTPS_PROXY",
    "NO_PROXY",
)


@dataclass(frozen=True)
class AgentRequest:
    """One run: the checkout on the issue branch, the commit `base` from which the work of the
    branch counts, the ref of the default branch whose hook configuration checks it, the text of
    the task, the row of the job for the telemetry, and whether to install the git hooks, which
    only a process with no GitHub credential does."""

    checkout: Path
    base: str
    default_ref: str
    task: str
    row: str
    install_hooks: bool
    item: int | None = None
    ends: datetime | None = None


class AgentSpend(BaseModel):
    """The model requests and the tokens of a run, or of the runs of an item. A record of an
    earlier version holds more keys, which are left out."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    requests: int = 0
    input_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: AgentSpend) -> AgentSpend:
        return AgentSpend(
            requests=self.requests + other.requests,
            input_tokens=self.input_tokens + other.input_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class ToolStats(BaseModel):
    """The tool and model-call statistics of a run for the Job result line (#5176, #5179)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    calls: int = 0
    errors: int = 0
    top: str = "none"
    error_class: str = "none"
    model: str | None = None
    route: str | None = None
    models: int | None = None
    input_tokens_p50: int | None = None
    input_tokens_max: int | None = None
    cost_usd_micros: int | None = None


class AgentReport(BaseModel):
    """How a run ended. `reason` is empty when the branch holds committed work that passes the
    hooks. Else it says why not, with the class of the failure, and for a failed hook the name of
    the check and the end of its output. `added` says that the run added a commit. `limit` is the
    setting of `roadmap.implement` that stopped the run, `deadline` for a run whose time ran
    out, or empty (#4589). `error` is the class name of the exception that ended the run after a
    model call, or empty (#11674)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    added: bool = False
    reason: str = ""
    failure: FailureClass | None = None
    check: str = ""
    log: str = ""
    last_message: str = ""
    warnings: tuple[str, ...] = ()
    repair_rounds: int = 0
    limit: str = ""
    error: str = ""
    spend: AgentSpend = AgentSpend()
    tools: ToolStats = ToolStats()


@dataclass(frozen=True)
class _Turn:
    """One turn of the conversation: why the model run ended early, or empty, and the last text of
    the model, with each secret masked."""

    reason: str = ""
    failure: FailureClass | None = None
    last_message: str = ""
    limit: str = ""


@dataclass(frozen=True)
class _HookFailure:
    check: str
    output: str
    timed_out: bool = False


@dataclass
class _ToolLog:
    """Writes one line of the Job log for each tool call, and counts the calls. A line holds no
    argument and no output: either can hold a secret."""

    calls: int = 0
    errors: Counter[tuple[str, str]] = field(default_factory=Counter[tuple[str, str]])

    def seen(self, tool: str, outcome: ToolOutcome, error_class: ToolErrorClass) -> None:
        self.calls += 1
        if error_class is not ToolErrorClass.NONE:
            self.errors[(tool, error_class.value)] += 1
        line = MESSAGES.roadmap.agent_tool_call.format(
            number=self.calls, tool=tool, outcome=outcome.value
        )
        print_muted(mask_secrets(line), safe=True)

    def stats(self) -> ToolStats:
        by_tool: Counter[str] = Counter()
        for (tool, _), count in self.errors.items():
            by_tool[tool] += count
        top = min(by_tool, key=lambda tool: (-by_tool[tool], tool), default="none")
        classes = [(-count, klass) for (tool, klass), count in self.errors.items() if tool == top]
        return ToolStats(
            calls=self.calls,
            errors=sum(by_tool.values()),
            top=top,
            error_class=min(classes, default=(0, "none"))[1],
        )


def usage_limits(implement: RoadmapImplementConfig) -> UsageLimits:
    """The limits of one run: `roadmap.implement.max_requests` and `max_tool_calls`."""
    return UsageLimits(
        request_limit=implement.max_requests, tool_calls_limit=implement.max_tool_calls
    )


def repository_warnings(checkout: Path, *, has_hooks: bool) -> tuple[str, ...]:
    """What the repository of `checkout` lacks of the things that a job works with. `has_hooks`
    says whether the default branch holds a hook configuration."""
    texts = MESSAGES.roadmap
    warnings: list[str] = []
    if not has_hooks:
        warnings.append(texts.agent_warning_no_hooks.format(file=CONST_PRE_COMMIT_CONFIG_FILENAME))
    makefile = checkout / _MAKEFILE
    if not makefile.is_file():
        warnings.append(texts.agent_warning_no_makefile.format(file=_MAKEFILE))
        return tuple(warnings)
    text = makefile.read_text(encoding="utf-8", errors="replace")
    held = {name for found in _RULE_LINE.finditer(text) for name in found["names"].split()}
    if missing := [name for name in CONST_ROADMAP_IMPLEMENT_MAKE_TARGETS if name not in held]:
        named = ", ".join(f"`{name}`" for name in missing)
        warnings.append(texts.agent_warning_make_targets.format(file=_MAKEFILE, targets=named))
    return tuple(warnings)


def environment(checkout: Path, home: Path) -> dict[str, str]:
    """The variables of the shell of the agent and of the hooks: a scratch `home`, so no git
    configuration, credential helper or key of the user reaches them, no system git configuration,
    no prompt for a password, the cache of the hook environments, the cache of `uv` where the user
    keeps it, and first on PATH the folders in which a setup command puts the tools of the
    checkout. It sets no package index: another index makes `uv sync` resolve `uv.lock` again and
    write the address of that index into it."""
    settings = load_settings()
    cache = resolve_data_path(settings.data.cache_dir)
    tools = (checkout / "node_modules" / ".bin", checkout / ".venv" / "bin")
    env = {
        "PATH": os.pathsep.join([*map(str, tools), os.environ.get("PATH", os.defpath)]),
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        CONST_PRE_COMMIT_HOME_ENV: str(cache / CONST_PRE_COMMIT_HOME_DIR),
        "UV_CACHE_DIR": os.environ.get("UV_CACHE_DIR") or user_cache_dir("uv"),
        "AI_AGENT": "devops-implement",
    }
    env.update({name: os.environ[name] for name in _PASSED_VARIABLES if os.environ.get(name)})
    return env


def _seconds_left(ends: datetime | None) -> float | None:
    """Seconds remaining until `ends`, clamped to 0.0, or None when no end time is set (#8522)."""
    if ends is None:
        return None
    return max(0.0, (ends - datetime.now(UTC)).total_seconds())


def pre_commit(
    checkout: Path, env: dict[str, str], *args: str, limit: float | None = None, cut: bool = True
) -> tuple[int, str]:
    """Run `pre-commit <args>` in the checkout: its exit status, and the masked end of its output.
    With `cut=False` it returns the full masked output. The child is no `git` client, so it gets no
    token."""
    effective = (
        float(load_settings().roadmap.implement.command_timeout_seconds) if limit is None else limit
    )
    try:
        done = run_subprocess(
            [BIN_PRE_COMMIT, *args], cwd=checkout, env=env, quiet=True, timeout=effective
        )
    except subprocess.TimeoutExpired:
        command = f"{BIN_PRE_COMMIT} {' '.join(args)}"
        text = MESSAGES.roadmap.agent_command_timeout.format(command=command, seconds=effective)
        return _TIMED_OUT, text
    output = mask_secrets(f"{done.stdout or ''}{done.stderr or ''}").strip()
    if not cut:
        return done.returncode, output
    return done.returncode, output[-CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS:]


def _failed_hooks(output: str) -> str:
    """The failed hooks of a pre-commit run, as `<id> [<exit code>]`, or `<id> [files modified]`
    when the hook changed files and gave no exit code. The entries come from the lines directly
    below a `Failed` status line, in the order of the configuration."""
    entries: list[str] = []
    for found in _FAILED_HOOK.finditer(output):
        code = found.group("code")
        mark = code if code is not None else MESSAGES.roadmap.agent_hook_files_modified
        entries.append(f"{found.group('id')} [{mark}]")
    return ", ".join(entries)


def trusted_config(checkout: Path, ref: str, folder: Path) -> Path | None:
    """The hook configuration of commit `ref`, written to `folder`, or None when `ref` holds none.
    The commit decides: an edit of the file in the checkout turns no hook off."""
    name = CONST_PRE_COMMIT_CONFIG_FILENAME
    if not git(checkout, "ls-tree", "--name-only", ref, "--", name, operation=_OPERATION):
        return None
    text = git(checkout, "show", f"{ref}:{name}", operation=_OPERATION)
    target = folder / name
    target.write_text(f"{text}\n", encoding="utf-8")
    return target


def _hooks_failure(
    checkout: Path,
    env: dict[str, str],
    config: Path | None,
    base: str,
    *,
    ends: datetime | None = None,
) -> _HookFailure | None:
    """The first stage whose hooks fail on the commits from `base` to `HEAD`, or None."""
    if config is None:
        return None
    # A run reads the files of the checkout, so a change that no commit holds goes first.
    git(checkout, "reset", "--quiet", "--hard", "HEAD", operation=_OPERATION)
    cmd_limit = float(load_settings().roadmap.implement.command_timeout_seconds)
    for stage in _STAGES:
        left = _seconds_left(ends)
        if left is not None and left <= 0:
            text = MESSAGES.roadmap.agent_command_timeout.format(
                command=f"{BIN_PRE_COMMIT} {stage}", seconds=0
            )
            return _HookFailure(f"{BIN_PRE_COMMIT} {stage}", text, timed_out=True)
        capped_by_ends = left is not None and left <= cmd_limit
        limit = min(cmd_limit, left) if left is not None else None
        span = ("--from-ref", base, "--to-ref", "HEAD")
        status, output = pre_commit(
            checkout,
            env,
            "run",
            "--config",
            str(config),
            "--hook-stage",
            stage,
            *span,
            limit=limit,
            cut=False,
        )
        hooks = _failed_hooks(output) if status != 0 else ""
        line = MESSAGES.roadmap.agent_hooks_ran.format(
            stage=stage, status=status, hooks=f": {hooks}" if hooks else ""
        )
        print_muted(line, safe=True)
        if status != 0:
            return _HookFailure(
                f"{BIN_PRE_COMMIT} {stage}",
                output[-CONST_ROADMAP_IMPLEMENT_HOOK_OUTPUT_CHARS:],
                timed_out=status == _TIMED_OUT and capped_by_ends,
            )
    return None


def _last_text(messages: Sequence[ModelMessage]) -> str:
    texts = [
        part.content
        for message in messages
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, TextPart)
    ]
    return mask_secrets(texts[-1]) if texts else ""


@dataclass
class _Conversation:
    """The agent and its one conversation: the messages and the usage carry over from turn to turn,
    so the usage limits count the whole run."""

    agent: Agent[None, str]
    model: Any
    row: str
    limits: UsageLimits
    ends: datetime | None = None
    usage: RunUsage = field(default_factory=RunUsage)
    history: list[ModelMessage] = field(default_factory=list[ModelMessage])
    _attempt: Any = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        from devops_cli.roadmap.job_result import AttemptContext

        self._attempt = AttemptContext(start_time=0.0)

    def turn(self, message: str) -> _Turn:
        """One turn. A usage limit, a failed model call or an error of the workspace ends it with
        its reason. Raises `AICredentialsError` when the model refuses the key."""
        started = time.monotonic()
        sent = len(self.history)
        refused: AICredentialsError | None = None
        ended = _Turn()
        with capture_run_messages() as messages:
            try:
                result = self.agent.run_sync(
                    message,
                    message_history=self.history or None,
                    usage=self.usage,
                    usage_limits=self.limits,
                    timeout=_seconds_left(self.ends),
                    event_stream_handler=drain_events,
                )
                self.history = list(result.all_messages())
                ended = _Turn(last_message=mask_secrets(result.output))
            except RunTimedOut as exc:
                ended = _Turn(bounded_text(exc.message), FailureClass.TIMEOUT, limit="deadline")
            except UsageLimitExceeded as exc:
                # The run sets 2 limits, and the requests show which of them stopped it.
                under = self.usage.requests < (self.limits.request_limit or 0)
                limit = "max_tool_calls" if under else "max_requests"
                ended = _Turn(bounded_text(exc.message), FailureClass.LIMIT_REACHED, limit=limit)
            except UnexpectedModelBehavior as exc:
                reason = f"{type(exc).__name__}: {bounded_text(exc.message)}"
                ended = _Turn(reason, classify_failure(FailureEvidence(text=reason)))
            except ModelAPIError as exc:
                error = model_call_error(exc, "The agent's")
                if isinstance(error, AICredentialsError):
                    # Raised outside this handler, so a logged traceback holds no reply text.
                    refused = error
                ended = _Turn(str(error), FailureClass.PROVIDER)
            except (WorkspaceError, OSError) as exc:
                reason = f"{type(exc).__name__}: {bounded_text(str(exc))}"
                ended = _Turn(reason, FailureClass.CI_INFRA)
            finally:
                seconds = time.monotonic() - started
                turn_messages = messages[sent:]
                record_run_spend(self.model, turn_messages, seconds, stage=self.row)
                asked = str(getattr(self.model, "model_name", "unknown"))
                turn_replies = [m for m in turn_messages if isinstance(m, ModelResponse)]
                if turn_replies:
                    samples = [
                        (
                            reply.model_name or getattr(self.model, "served_model", None) or asked,
                            asked,
                            reply.usage.input_tokens,
                        )
                        for reply in turn_replies
                    ]
                    self._attempt.record_model(0, 0.0, samples=samples)
        if refused is not None:
            raise refused
        if ended.reason:
            return replace(ended, last_message=_last_text(messages))
        return ended

    def spend(self) -> AgentSpend:
        return AgentSpend(
            requests=self.usage.requests,
            input_tokens=self.usage.input_tokens,
            cache_read_tokens=self.usage.cache_read_tokens,
            output_tokens=self.usage.output_tokens,
        )

    def with_model_stats(self, tools: ToolStats, cost_usd_micros: int | None = None) -> ToolStats:
        """Attach per-request model and input-token summary fields from the conversation (#5176),
        and `cost_usd_micros`, the cost that the spend ledger tallied for the run, when the run
        gave one (#9645)."""
        if not self._attempt.model_request_counts:
            return tools
        return tools.model_copy(
            update={
                "cost_usd_micros": cost_usd_micros,
                "model": self._attempt.primary_model(),
                "route": self._attempt.primary_route(),
                "models": len(self._attempt.model_request_counts),
                "input_tokens_p50": self._attempt.input_tokens_p50(),
                "input_tokens_max": self._attempt.input_tokens_max(),
            }
        )


def _build_agent(
    model: Any, checkout: Path, env: dict[str, str], window: int, log: _ToolLog, row: str
) -> Agent[None, str]:
    """Stock `Coder` on a local workspace at `checkout`, with the repository context and the skills
    of the repository. It has no `delegate_task`, so the limits of the run cover all its work."""
    from pydantic_ai_harness.coder import Coder
    from pydantic_ai_harness.skills import Skills
    from pydantic_ai_harness.wrap_up_at_limits import WrapUpAtLimits

    from devops_cli.roadmap.tool_metrics import observe_tool_calls
    from devops_cli.roadmap.workspace_timeouts import fail_timed_out_calls

    instructions = with_style_request(load_task_prompt(_PROMPT))
    coder = Coder[None](
        instructions=instructions, autonomy="max", repo_context=True, sub_agents=False
    )
    from devops_cli.ai.models.gateway import gateway_retry_capabilities

    deadline = load_settings().roadmap.implement.request_timeout_seconds
    return Agent(
        TaskWindowModel(model, window),
        name="implement_coder",
        output_type=str,
        model_settings=ModelSettings(
            max_tokens=window // CONST_ROADMAP_IMPLEMENT_OUTPUT_WINDOW_SHARE,
            request_timeout=deadline,
        ),
        capabilities=[
            StepTraces(),
            *gateway_retry_capabilities(model),
            LocalWorkspace(checkout, env=env),
            coder,
            Skills[None](_SKILLS_DIR, missing_directories="skip"),
            WrapUpAtLimits[None](),
            observe_tool_calls(
                fail_timed_out_calls(Hooks[None]()), row=row, toolset="coder", seen=log.seen
            ),
        ],
    )


def _uncommitted(checkout: Path) -> str:
    return git(checkout, "status", "--porcelain", operation=_OPERATION)


def _work(conversation: _Conversation, checkout: Path, message: str) -> _Turn:
    """One turn, and a follow-up turn when it leaves a change that no commit holds."""
    ended = conversation.turn(message)
    if ended.reason or not (changed := _uncommitted(checkout)):
        return ended
    return conversation.turn(MESSAGES.roadmap.agent_commit_request.format(changed=changed))


def _checked(
    conversation: _Conversation, request: AgentRequest, env: dict[str, str], config: Path | None
) -> AgentReport:
    """The turns of the run and the hooks after them."""
    texts = MESSAGES.roadmap
    rounds = load_settings().roadmap.implement.repair_rounds
    start = git(request.checkout, "rev-parse", "HEAD", operation=_OPERATION)
    message = request.task
    used = 0
    while True:
        turn = _work(conversation, request.checkout, message)
        added = git(request.checkout, "rev-parse", "HEAD", operation=_OPERATION) != start
        report = AgentReport(added=added, last_message=turn.last_message, repair_rounds=used)
        if turn.reason:
            update = {"reason": turn.reason, "failure": turn.failure, "limit": turn.limit}
            return report.model_copy(update=update)
        span = f"{request.base}..HEAD"
        if git(request.checkout, "rev-list", "--count", span, operation=_OPERATION) == "0":
            update = {"reason": texts.agent_no_commit, "failure": FailureClass.NO_CHANGE_IN_FIX}
            return report.model_copy(update=update)
        if request.ends is not None and (_seconds_left(request.ends) or 0.0) <= 0:
            text = MESSAGES.roadmap.agent_command_timeout.format(
                command=f"{BIN_PRE_COMMIT} run", seconds=0
            )
            update = {"reason": text, "failure": FailureClass.TIMEOUT, "limit": "deadline"}
            return report.model_copy(update=update)
        failed = _hooks_failure(request.checkout, env, config, request.base, ends=request.ends)
        if failed is None:
            return report
        if failed.timed_out:
            return report.model_copy(
                update={
                    "reason": failed.output,
                    "failure": FailureClass.TIMEOUT,
                    "limit": "deadline",
                    "check": failed.check,
                    "log": failed.output,
                }
            )
        if used == rounds:
            return report.model_copy(
                update={
                    "limit": "repair_rounds",
                    "reason": texts.agent_hooks_failed.format(check=failed.check, rounds=rounds),
                    "failure": classify_failure(
                        FailureEvidence(check=failed.check, log=failed.output)
                    ),
                    "check": failed.check,
                    "log": failed.output,
                }
            )
        used += 1
        message = texts.agent_repair_request.format(check=failed.check, output=failed.output)


def _crash_report(exc: Exception) -> AgentReport:
    """The report of a run that `exc` ended after a model call (#11674). Its class is the class of
    a stop for the same error: `refused_tool` for a command that the process runner refused, else
    the class of the text. The error ends here, so an error that is a fault of the code, thus no
    `DevOpsCLIError` and no command past its time, leaves its traceback in the log."""
    if not isinstance(exc, (DevOpsCLIError, subprocess.TimeoutExpired)):
        logger.error(MESSAGES.roadmap.agent_crashed, exc_info=exc)
    error = type(exc).__name__
    failure = (
        FailureClass.REFUSED_TOOL
        if isinstance(exc, SecurityError)
        else classify_failure(FailureEvidence(text=f"{error}: {exc}"))
    )
    return AgentReport(reason=f"{error}: {bounded_text(str(exc))}", failure=failure, error=error)


def run_agent(model: Any, request: AgentRequest, *, window: int) -> AgentReport:
    """Run the agent on the task of `request` with `model`, whose context window is `window`, as
    the module says. Raises `AICredentialsError` when the model refuses the key. An error after the
    first completed model request, such as a failed git command, ends the run with a report that
    holds the spend of those requests (#11674). An error before that request raises."""
    from devops_cli.roadmap.job_result import attempt_context

    texts = MESSAGES.roadmap
    data = resolve_data_path(load_settings().data.dir)
    data.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="devops-agent-", dir=data) as scratch:
        home = Path(scratch)
        env = environment(request.checkout, home)
        config = trusted_config(request.checkout, request.default_ref, home)
        warnings = repository_warnings(request.checkout, has_hooks=config is not None)
        for warning in warnings:
            print_muted(warning, safe=True)
        left = _seconds_left(request.ends)
        if left is not None and left <= 0:
            text = texts.agent_command_timeout.format(
                command=f"{BIN_PRE_COMMIT} install --install-hooks", seconds=0
            )
            return AgentReport(
                reason=text, failure=FailureClass.TIMEOUT, limit="deadline", warnings=warnings
            )
        if (
            request.install_hooks
            and (request.checkout / CONST_PRE_COMMIT_CONFIG_FILENAME).is_file()
        ):
            cmd_limit = float(load_settings().roadmap.implement.command_timeout_seconds)
            capped_by_ends = left is not None and left <= cmd_limit
            limit = min(cmd_limit, left) if left is not None else None
            status, output = pre_commit(
                request.checkout, env, "install", "--install-hooks", limit=limit
            )
            if status != 0:
                late = status == _TIMED_OUT and capped_by_ends
                return AgentReport(
                    reason=texts.agent_hooks_install_failed.format(output=output),
                    failure=FailureClass.TIMEOUT if late else FailureClass.CI_INFRA,
                    limit="deadline" if late else "",
                    warnings=warnings,
                )
        log = _ToolLog()
        conversation = _Conversation(
            _build_agent(model, request.checkout, env, window, log, request.row),
            model,
            request.row,
            usage_limits(load_settings().roadmap.implement),
            ends=request.ends,
        )
        task = "\n\n".join([request.task, *warnings])
        # The spend ledger adds the cost of each request to the attempt context (#9645).
        with attempt_context() as spend:
            try:
                report = _checked(conversation, replace(request, task=task), env, config)
            except AICredentialsError, GitHubUnauthenticatedError, ServiceStoppingError:
                raise
            except Exception as exc:
                if conversation.usage.requests == 0:
                    raise
                report = _crash_report(exc)
            finally:
                # The usage errors of `devops` commands that the agent ran reach job telemetry
                # (#5453).
                ImplementUsageLedger().drain(home)
        return report.model_copy(
            update={
                "warnings": warnings,
                "spend": conversation.spend(),
                "tools": conversation.with_model_stats(
                    log.stats(), spend.cost_usd_micros if spend.model_calls else None
                ),
            }
        )


__all__ = [
    "AgentReport",
    "AgentRequest",
    "AgentSpend",
    "ToolStats",
    "environment",
    "pre_commit",
    "repository_warnings",
    "run_agent",
    "trusted_config",
    "usage_limits",
]
