"""Roadmap execution exceptions."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from devops_cli.config.constants import CONST_EXIT_TEMPFAIL
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.git import GitHubOperationError


class RoadmapRunError(DevOpsCLIError):
    """Raised when one or more roadmap jobs fail during execution."""

    def __init__(
        self,
        message: str,
        *,
        failed_jobs: Sequence[str] = (),
        details: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self.failed_jobs = tuple(failed_jobs)
        extra = dict(details) if details is not None else {}
        if failed_jobs and "failed_jobs" not in extra:
            extra["failed_jobs"] = list(failed_jobs)
        super().__init__(message, details=extra, **kwargs)

    @property
    def is_configuration_only(self) -> bool:
        """Whether every job failure in the round's cause group was a ConfigurationError."""
        cause = self.__cause__
        if isinstance(cause, BaseExceptionGroup):
            match, rest = cause.split(ConfigurationError)
            return match is not None and rest is None
        return isinstance(cause, ConfigurationError)

    @property
    def is_network_only(self) -> bool:
        """Whether every job failure in the round's cause group was a `GitNetworkError` (#10637)."""
        from devops_cli.exceptions.git import GitNetworkError

        cause = self.__cause__
        if isinstance(cause, BaseExceptionGroup):
            match, rest = cause.split(GitNetworkError)
            return match is not None and rest is None
        return isinstance(cause, GitNetworkError)


class ServiceStoppingError(RoadmapRunError):
    """Raised when a request ends because the Service is stopping (#2753).

    The request budget raises it for a request that would wait for the window: the stop does
    not wait. The round that gets it is not at fault, so it is no failed round of its job.
    """

    error_code = "SERVICE_STOPPING"


class SharedStateUnavailableError(RoadmapRunError):
    """Raised when a coordination key of `valkey-roadmap` cannot be read or written, or when the
    store lost its sentinel (#4563).

    A coordination key guards a cap or a hold of each pod, such as a request window, the
    GraphQL hold or the halt of the identity. A local copy would let each pod pass the cap, so
    the caller fails closed: it starts no round, and its exit status 75 (`EX_TEMPFAIL`) makes
    the engine run it again.
    """

    error_code = "SHARED_STATE_UNAVAILABLE"
    exit_code = CONST_EXIT_TEMPFAIL


class RequestWindowFullError(RoadmapRunError):
    """Raised when a shared GitHub request window stays full for longer than the process can wait
    (#11593).

    A full window is a state of the Service and no fault of the item, so the step writes no stop,
    and its exit status 75 (`EX_TEMPFAIL`) lets a later run take the item again.
    """

    error_code = "REQUEST_WINDOW_FULL"
    exit_code = CONST_EXIT_TEMPFAIL


class BrainStoreError(DevOpsCLIError):
    """Raised when the project brain in `valkey-roadmap` cannot take or give a write (#9691).

    A failed write is an error to its writer, never a silent miss (ADR 0072 item 3): the message
    names the step and the command, and never a value of an entry. A retry is safe, because the
    proposal id is a hash of its content.
    """

    error_code = "BRAIN_STORE_ERROR"


class BrainEndpointError(DevOpsCLIError):
    """Raised when a call to the brain endpoint gives no answer that the caller can use (#9694).

    `outcome` is the label of the call in `devops_cli_brain_client_calls_total`. The message names
    the cause and the setting that repairs it, and never the token or the URL. With `quotes_server`,
    it is in the words of the server, which can repeat an argument of the call.
    """

    error_code = "BRAIN_ENDPOINT_ERROR"
    outcome = "error"
    quotes_server = False

    @property
    def cause(self) -> str:
        """The text for a file: the message, or the class of an error in the words of the server."""
        return type(self).__name__ if self.quotes_server else str(self)


class BrainEndpointRefusedError(BrainEndpointError):
    """Raised when the endpoint, or the proxy before it, refuses the client: a missing or wrong
    token, a redirect to a login page, or an address that the egress check refuses. A person
    repairs it, so the client does not try again and does not hide it behind a local answer."""

    error_code = "BRAIN_ENDPOINT_REFUSED"
    outcome = "refused"


class BrainEndpointRecordError(BrainEndpointError):
    """Raised when the endpoint refuses a request for the form of its record: it is too large
    (`refused:http_413`), or the server does not read it (`refused:schema`). `rule` names the
    cause, and `max_schema` is the highest schema of the server when the answer tells it."""

    error_code = "BRAIN_ENDPOINT_RECORD_REFUSED"

    def __init__(self, message: str, *, rule: str, max_schema: int | None = None) -> None:
        super().__init__(message)
        self.rule = rule
        self.max_schema = max_schema


class BrainEndpointStoreError(BrainEndpointError):
    """Raised when the endpoint answers that its store does not."""

    error_code = "BRAIN_ENDPOINT_STORE_UNAVAILABLE"
    outcome = "store_unavailable"


class BrainEndpointUnavailableError(BrainEndpointError):
    """Raised when the endpoint does not answer: a timeout, a 5xx, a failed connection, an answer
    that is not one of the endpoint, or an open breaker after one of them."""

    error_code = "BRAIN_ENDPOINT_UNAVAILABLE"
    outcome = "unavailable"


class BrainMemoryError(DevOpsCLIError):
    """Raised when the push of the memory notes stops before it sends a record (#9696): the notes
    cannot be read, the local gate or gitleaks cannot run, or too many entries would end.
    The message names the cause and never a text of a note."""

    error_code = "BRAIN_MEMORY_ERROR"


def ended_by_stop(exc: BaseException) -> bool:
    """Whether `exc` is the error of a request that ended because the Service is stopping
    (`ServiceStoppingError`), or has it as its cause. A group is a stop when each member is: a
    group that holds a real failure is a failure (#2753)."""
    if isinstance(exc, ServiceStoppingError):
        return True
    if isinstance(exc, BaseExceptionGroup):
        return all(ended_by_stop(sub) for sub in exc.exceptions)
    return exc.__cause__ is not None and ended_by_stop(exc.__cause__)


class RoadmapImplementError(DevOpsCLIError):
    """Raised when `devops roadmap implement` refuses to start a step, or cannot read its inputs.

    A refused step has made no model request and changed nothing in the checkout.
    """

    error_code = "ROADMAP_IMPLEMENT_REFUSED"


class PhaseOutputError(RoadmapImplementError):
    """Raised when `publish` cannot read an output of the agent phase as data: a link in its path, a
    file that is not a regular file, a file over its size limit, or text that is not the model of
    the file (#6601)."""


class PublishRefusedError(RoadmapImplementError):
    """Raised when `publish` refuses the patch of the agent phase before the push: git cannot apply
    it, or it adds or changes a link, a gitlink, `.gitmodules` or a workflow file that the plan does
    not name (#6601). The message names the reason and each path, masked."""


class HeadMovedError(RoadmapImplementError):
    """Raised when `open_checkout` finds a remote head branch whose tip differs from `status.head_sha`
    (#6359), and when `mark_ready` or `mark_draft` finds a remote head that is not the expected
    head (#9273)."""


class RoadmapItemChangedError(GitHubOperationError):
    """Raised before a job's field write that would revert a change made since it read the Item.

    The job planned without that change, so writing would revert it (ADR 0042). Nothing is
    written; the next run reads the issue again and plans with the change.
    """

    error_code = "ROADMAP_ITEM_CHANGED"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "roadmap.item.set_field",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            operation=operation,
            details=details,
        )


class RoadmapEditLostError(RoadmapItemChangedError):
    """Raised after a write that replaced an edit that someone made during that write (#9783).

    GitHub has no conditional write of an issue, so the store finds such an edit only after its
    `PATCH`. Unlike `RoadmapItemChangedError`, the text of the write is on the issue, and the edit
    is not. So a job reports this error and does not count the item as skipped (#11968).
    """

    error_code = "ROADMAP_EDIT_LOST"


class RoadmapStatusLostError(GitHubOperationError):
    """Raised after a Status write when the issue, read again, holds another Status (#5018).

    Another writer changed the issue between the write and the read, so the Status that the job
    wrote is lost. The next round of the job derives the Status again from the issue as it is.
    """

    error_code = "ROADMAP_STATUS_LOST"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "roadmap.item.write_status",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            operation=operation,
            details=details,
        )


class RoadmapRecordMarkLostError(GitHubOperationError):
    """Raised after a job record write when a mark remains missing after two rewrites (#4555).

    Another writer repeatedly overwrote the mark between the write and the read-back.
    """

    error_code = "ROADMAP_RECORD_MARK_LOST"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "roadmap.item.set_marks",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            operation=operation,
            details=details,
        )


class RoadmapClaimError(DevOpsCLIError):
    """Raised when a claim of a roadmap Item is refused, because another owner holds it or
    because the issue is no Item (#2910).

    Nothing is written. `owner` names the owner that holds the Item, when one does.
    """

    error_code = "ROADMAP_ITEM_CLAIMED"

    def __init__(
        self,
        message: str,
        *,
        owner: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.owner = owner
        super().__init__(message, details={"owner": owner, **(details or {})})


class RoadmapRefineError(DevOpsCLIError):
    """Raised after a refine run in which the model call failed for one or more items, and for an
    item whose deferred parts are not all filed (#11230).

    Refine skipped each such item and wrote the others first. The message names each skipped
    item with its error's class and schema violation count, never the model's text.
    `readied_count` is the number of items the same run set Ready before it failed.
    """

    error_code = "ROADMAP_REFINE_FAILED"

    def __init__(
        self,
        message: str,
        *,
        failed_items: Sequence[int] = (),
        readied_count: int = 0,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.failed_items = tuple(failed_items)
        self.readied_count = readied_count
        super().__init__(
            message,
            details={
                "failed_items": list(self.failed_items),
                "readied_count": readied_count,
                **(details or {}),
            },
        )


class RoadmapAlternativesError(DevOpsCLIError):
    """Raised after an alternatives run that tried items, wrote no check, and recorded a failure
    that is an infrastructure cut or that is not a refused result.

    The job recorded each failure in the job record of its item first (#2949). A run that checks
    at least one item does not raise. A run whose failures are all refused results with no
    infrastructure cut does not raise (#10714). The message names each skipped item with its
    reason, never the model's text.
    """

    error_code = "ROADMAP_ALTERNATIVES_FAILED"

    def __init__(
        self,
        message: str,
        *,
        failed_items: Sequence[int] = (),
        details: dict[str, Any] | None = None,
    ) -> None:
        self.failed_items = tuple(failed_items)
        super().__init__(
            message,
            details={"failed_items": list(self.failed_items), **(details or {})},
        )


class RoadmapStageError(DevOpsCLIError):
    """Raised after a stage run in which one or more items failed (#2654).

    The job staged each other item first. The message names each failed item and says why,
    never with the model's text; `failed_items` holds their numbers.
    """

    error_code = "ROADMAP_STAGE_FAILED"

    def __init__(
        self,
        message: str,
        *,
        failed_items: Sequence[int] = (),
        details: dict[str, Any] | None = None,
    ) -> None:
        self.failed_items = tuple(failed_items)
        super().__init__(
            message,
            details={"failed_items": list(self.failed_items), **(details or {})},
        )


class RoadmapTimeBudgetError(DevOpsCLIError):
    """Raised before a model call of a step whose time budget is spent (#5363).

    The message names the setting, its value and the work that does not start. The step that
    stops on it passes the failure class `timeout` itself.
    """

    error_code = "ROADMAP_TIME_BUDGET"


class RoadmapPullReviewLimitError(DevOpsCLIError):
    """Raised before the model call of the step `review` when its request is over the cap of new
    tokens of one review (#5969).

    The message names the setting `roadmap.review.token_budget`, its value and the count of the
    request. The step stops with the failure class `limit_reached`.
    """

    error_code = "ROADMAP_PULL_REVIEW_LIMIT"


class RoadmapStageDegenerateError(RoadmapStageError):
    """Raised for an item whose plan reply holds a placeholder in every text of the plan (#4204).

    The same request would give the same reply, so the job sends no second request. The error has
    the code of `RoadmapStageError`; the stage metric counts it under the result `degenerate`.
    """


class RoadmapIntakeError(DevOpsCLIError):
    """Raised after an intake round in which the writes failed for one or more candidates.

    Intake skipped each such candidate and wrote the others first (#1443). The message names
    each skipped candidate, by issue number or, for one never filed, by title, with its error's
    class; `failed_items` holds the numbers.
    """

    error_code = "ROADMAP_INTAKE_FAILED"

    def __init__(
        self,
        message: str,
        *,
        failed_items: Sequence[int] = (),
        details: dict[str, Any] | None = None,
    ) -> None:
        self.failed_items = tuple(failed_items)
        super().__init__(
            message,
            details={"failed_items": list(self.failed_items), **(details or {})},
        )


class RoadmapIntakeFallbackCountError(DevOpsCLIError):
    """Raised when an intake model returns a proposal without a published fallback count.

    Intake raises it instead of recording `fallbacks=0` for a candidate whose own decision
    published no count (#12260).
    """

    error_code = "ROADMAP_INTAKE_FALLBACK_COUNT_MISSING"


class RoadmapMcpUnavailableError(DevOpsCLIError):
    """Raised when the MCP server is unavailable at job start (#3221)."""

    error_code = "ROADMAP_MCP_UNAVAILABLE"

    def __init__(
        self,
        url: str,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.url = url
        super().__init__(
            message or f"MCP server at '{url}' is unavailable.",
            details={"url": url, **(details or {})},
        )


class RoadmapReviewError(DevOpsCLIError):
    """Raised when `devops roadmap review run` cannot resolve its window, read git or load a catalog.

    The fact catalog came with #4692, the git facts with #4686. The review writes no file. The message names the option, the tag, the time, the git command
    or the catalog fact and field that failed. A failed read of one catalog fact does not raise:
    the fact gets the status `error`.
    """

    error_code = "ROADMAP_REVIEW_FAILED"


class RoadmapOpenRefusedError(DevOpsCLIError):
    """Raised when devops roadmap step open refuses to open or update a pull request (#5020)."""

    error_code = "ROADMAP_OPEN_REFUSED"
