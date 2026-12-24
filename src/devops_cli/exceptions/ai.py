"""AI, LLM, and prompt-related exception definitions for devops-cli."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from devops_cli.config.constants import (
    CONST_EXIT_ERROR_INFERENCE,
    CONST_EXIT_FAILURE,
    CONST_MAX_ERROR_DETAIL_LENGTH,
)
from devops_cli.exceptions.base import DevOpsCLIError


class LLMInferenceError(DevOpsCLIError, ValueError):
    """Base exception for LLM provider invocation failures."""

    error_code = "LLM_INFERENCE_ERROR"
    exit_code = CONST_EXIT_ERROR_INFERENCE

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        model: str | None = None,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details = {"provider": provider, "model": model}
        if details:
            err_details.update(details)
        super().__init__(message, exit_code=exit_code, details=err_details)


class TokenCountError(LLMInferenceError):
    """Raised when the tiktoken encoding is unavailable, so no exact token count exists."""

    error_code = "TOKEN_COUNT_ERROR"


def _http_status_of_cause(cause: Exception) -> int | None:
    """The HTTP status of the reply that `cause` names, or None when it has none.

    An `EmbeddingsError` and an `AIClientError` carry `status`, a pydantic-ai `ModelHTTPError`
    carries `status_code`, and an `httpx2.HTTPStatusError` carries the reply of the request.
    """
    statuses = (
        getattr(cause, "status", None),
        getattr(cause, "status_code", None),
        getattr(getattr(cause, "response", None), "status_code", None),
    )
    return next((status for status in statuses if isinstance(status, int)), None)


class ModelGatewayUnreachableError(LLMInferenceError):
    """Raised when a model call through the gateway fails, so the command decided and wrote nothing.

    A cause with HTTP status 429 names the request limit that the gateway reached, because the
    gateway answered. Another cause says that the gateway did not answer.
    """

    error_code = "MODEL_GATEWAY_UNREACHABLE"
    exit_code = CONST_EXIT_FAILURE

    def __init__(self, gateway: str, cause: Exception, *, consequence: str) -> None:
        from devops_cli.security.sanitizer import mask_secrets, mask_uri_credentials

        safe_gateway = mask_uri_credentials(gateway)
        safe_cause = mask_secrets(str(cause)[:200])
        cause_note = f"({type(cause).__name__}: {safe_cause})"
        message = (
            f"The model gateway {safe_gateway} answered HTTP 429: the request limit is reached "
            f"{cause_note}, so {consequence}. Run it again after the request limit resets."
            if _http_status_of_cause(cause) == HTTPStatus.TOO_MANY_REQUESTS
            else f"The model gateway {safe_gateway} did not answer {cause_note}, so {consequence}."
            " Run it again once the gateway answers."
        )
        super().__init__(message, details={"gateway": safe_gateway})


class CapabilityDegradationError(DevOpsCLIError, ValueError):
    """Raised when a fallback or failover model breaches minimum capability tier requirements."""

    error_code = "CAPABILITY_DEGRADATION"

    def __init__(
        self,
        message: str,
        *,
        role: str,
        required_tier_b: int,
        model: str,
        candidate_tier_b: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details: dict[str, Any] = {
            "role": role,
            "required_tier_b": required_tier_b,
            "model": model,
            "candidate_tier_b": candidate_tier_b,
        }
        if details:
            err_details.update(details)
        super().__init__(message, details=err_details)


class ModelBundleError(DevOpsCLIError, ValueError):
    """Raised when an AI model bundle cannot be located, resolved, or loaded."""

    error_code = "MODEL_BUNDLE_ERROR"

    def __init__(
        self,
        message: str,
        *,
        bundle_path: str | None = None,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details = {"bundle_path": bundle_path}
        if details:
            err_details.update(details)
        super().__init__(message, exit_code=exit_code, details=err_details)


class HarnessValidationError(DevOpsCLIError, ValueError):
    """Raised when an AI evaluation or harness schema validation fails."""

    error_code = "HARNESS_VALIDATION_ERROR"

    def __init__(
        self,
        message: str,
        *,
        field_name: str | None = None,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details = {"field_name": field_name}
        if details:
            err_details.update(details)
        super().__init__(message, exit_code=exit_code, details=err_details)


class ReviewSessionExistsError(DevOpsCLIError):
    """Raised when a review is published under the name of a session that is already published."""

    error_code = "REVIEW_SESSION_EXISTS"

    def __init__(self, name: str, *, staging: str) -> None:
        bounded_name = name[:CONST_MAX_ERROR_DETAIL_LENGTH]
        bounded_staging = staging[:CONST_MAX_ERROR_DETAIL_LENGTH]
        super().__init__(
            f"Review session {bounded_name} was not published: a session of that name already "
            f"exists. The review's files are in {bounded_staging}.",
            details={"session": bounded_name, "staging": bounded_staging},
        )


class ReviewHandOffRefusedError(DevOpsCLIError):
    """Raised when `devops review intake` refuses a session that is not on merged code."""

    error_code = "REVIEW_HAND_OFF_REFUSED"

    def __init__(self, message: str, *, session: str) -> None:
        super().__init__(message, details={"session": session})


class ReviewScannerMissingError(DevOpsCLIError):
    """Raised when a review in the pod of a runner Job needs a scanner that its image lacks."""

    error_code = "REVIEW_SCANNER_MISSING"

    def __init__(self, scanners: list[str]) -> None:
        names = ", ".join(scanners)
        super().__init__(
            f"The review is not clean: the runner image lacks {names}, so the files it scans "
            "went unscanned. Add each scanner to the devtools image (#3827).",
            details={"scanners": list(scanners)},
        )


class LibraryIngestionError(DevOpsCLIError):
    """Base exception for package introspection and library ingestion errors."""

    error_code = "LIBRARY_INGESTION_ERROR"


class LibraryNotFoundError(LibraryIngestionError):
    """Raised when target package could not be loaded or found in the environment."""

    error_code = "LIBRARY_NOT_FOUND_ERROR"


class DocsIngestionError(DevOpsCLIError):
    """Base exception for documentation ingestion errors."""

    error_code = "DOCS_INGESTION_ERROR"


class StructuredOutputSchemaError(DevOpsCLIError, ValueError):
    """Raised when a schema class is missing or invalid for structured LLM output generation."""

    error_code = "STRUCTURED_OUTPUT_SCHEMA_INVALID"


class TaskPromptNotFoundError(DevOpsCLIError):
    """Raised when a prompt name is not a file of the `ai/tasks/` folder of the package."""

    error_code = "TASK_PROMPT_NOT_FOUND"

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(
            f"The task prompt {name!r} is not a file of the ai/tasks/ folder of devops-cli.",
            details={"name": name},
        )


class PageTextError(DevOpsCLIError):
    """Raised when the browser server gives no usable text for a page.

    `reason` tells what failed: the HTTP error status that the page answered with, the network
    error or the timeout of the browser, or that the page ended on another kind of address. `status`
    is that HTTP status, else None. The message and the details hold no page URL.
    """

    error_code = "PAGE_TEXT_ERROR"
    exit_code = CONST_EXIT_FAILURE

    def __init__(self, reason: str, *, status: int | None = None) -> None:
        self.reason = reason
        self.status = status
        super().__init__(
            f"A page fetch failed: {reason}.",
            details={"status": status} if status is not None else None,
        )


_PYDANTIC_AI_NAMES: frozenset[str] = frozenset(
    {
        "ApprovalRequired",
        "CallDeferred",
        "ModelRetry",
        "SkipToolExecution",
        "ToolFailed",
        "UnexpectedModelBehavior",
    }
)


class RagIngestError(DevOpsCLIError, RuntimeError):
    """Raised when one or more repositories fail during RAG ingestion, or when the delete of the
    points of a removed repository fails. The pass exits 75 (`EX_TEMPFAIL`) when each failure
    has a typed transient error, and 1 otherwise.

    A typed transient error is an embedding fault with `is_transient`, a Qdrant failure with a
    transient cause, a GitHub answer that could not be read, or an unknown rate limit. A job that
    retries exit 75 runs the pass again (#9373).
    """

    error_code = "RAG_INGEST_FAILED"
    exit_code = CONST_EXIT_FAILURE


class WebSearchError(DevOpsCLIError):
    """Base of the errors of `web_search`. A caller that cannot stop on a search catches it."""

    error_code = "WEB_SEARCH_ERROR"
    exit_code = CONST_EXIT_FAILURE


class SearchFailed(WebSearchError):
    """Raised when no provider of a web search answered: each one failed, was skipped, or the
    deadline ended the search."""

    error_code = "WEB_SEARCH_FAILED"


class SearchQueryRefused(WebSearchError):
    """Raised when the guard stops a web search query before any provider runs. The message names
    the rule and never holds the query."""

    error_code = "WEB_SEARCH_QUERY_REFUSED"


def __getattr__(name: str) -> Any:
    if name in _PYDANTIC_AI_NAMES:
        from devops_cli.exceptions import ai_pydantic

        val = getattr(ai_pydantic, name)
        globals()[name] = val
        return val
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if TYPE_CHECKING:
    from devops_cli.exceptions.ai_pydantic import (
        ApprovalRequired,
        CallDeferred,
        ModelRetry,
        SkipToolExecution,
        ToolFailed,
        UnexpectedModelBehavior,
    )

__all__ = [
    "ApprovalRequired",
    "CallDeferred",
    "CapabilityDegradationError",
    "DocsIngestionError",
    "HarnessValidationError",
    "LLMInferenceError",
    "LibraryIngestionError",
    "LibraryNotFoundError",
    "ModelBundleError",
    "ModelRetry",
    "PageTextError",
    "RagIngestError",
    "ReviewScannerMissingError",
    "SearchFailed",
    "SearchQueryRefused",
    "SkipToolExecution",
    "StructuredOutputSchemaError",
    "ToolFailed",
    "UnexpectedModelBehavior",
    "WebSearchError",
]
