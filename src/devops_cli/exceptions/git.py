"""Git-related exception definitions for devops-cli."""

from __future__ import annotations

from typing import Any

from devops_cli.config.constants import (
    CONST_MAX_ERROR_DETAIL_LENGTH,
    CONST_MSG_BRANCH_INVALID,
)
from devops_cli.exceptions.base import DevOpsCLIError


def _bounded_detail(value: Any) -> Any:
    """A detail as an error carries it: a number as it is, anything else as text of at most
    `CONST_MAX_ERROR_DETAIL_LENGTH` characters."""
    if isinstance(value, int | float):
        return value
    return str(value)[:CONST_MAX_ERROR_DETAIL_LENGTH]


class GitOperationError(DevOpsCLIError, ValueError):
    """Base exception for Git repository and branch operation failures."""

    error_code = "GIT_OPERATION_ERROR"

    def __init__(
        self,
        message: str,
        *,
        operation: str | None = None,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details = {"operation": operation} if operation else {}
        if details:
            err_details.update(details)
        super().__init__(message, exit_code=exit_code, details=err_details)


class GitNetworkError(GitOperationError):
    """Raised when a git call to a remote kept failing on the network after its retries: a
    timeout, a refused or reset connection, a failed name lookup or an HTTP 5xx answer (#10637).
    The failure is handled: the next round tries again, and no row waits for it."""

    error_code = "GIT_NETWORK_ERROR"

    def __init__(self, message: str, *, operation: str | None = None) -> None:
        super().__init__(
            message, operation=operation, details={"class": "network", "severity": "handled"}
        )


class InvalidBranchNameError(GitOperationError):
    """Raised when a proposed Git branch name violates naming conventions."""

    error_code = "INVALID_BRANCH_NAME"

    def __init__(
        self,
        branch_name: str,
        reason: str = CONST_MSG_BRANCH_INVALID,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        msg = f"Invalid branch name '{branch_name}': {reason}"
        err_details = {"branch_name": branch_name, "reason": reason}
        if details:
            err_details.update(details)
        super().__init__(
            msg,
            operation="branch_validation",
            details=err_details,
        )


class BranchAlreadyExistsError(GitOperationError):
    """Raised when attempting to create a branch that already exists."""

    error_code = "BRANCH_ALREADY_EXISTS"

    def __init__(
        self,
        branch_name: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        msg = f"Branch '{branch_name}' already exists"
        err_details = {"branch_name": branch_name}
        if details:
            err_details.update(details)
        super().__init__(
            msg,
            operation="branch_create",
            details=err_details,
        )


class GitHubOperationError(DevOpsCLIError, RuntimeError):
    """Exception raised for GitHub API or CLI automation failures."""

    error_code = "GITHUB_OPERATION_FAILED"

    def __init__(
        self,
        message: str,
        *,
        operation: str | None = None,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details = {"operation": operation} if operation else {}
        if details:
            err_details.update(details)
        super().__init__(message, exit_code=exit_code, details=err_details)


class GitHubApiAccessRefusedError(GitHubOperationError):
    """Raised when an agent caller attempts a protected mutating `devops gh api` request (#5316)."""

    error_code = "GITHUB_API_ACCESS_REFUSED"

    def __init__(
        self,
        message: str,
        *,
        method: str,
        endpoint: str,
        route_class: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details = {"method": method, "endpoint": endpoint, "route_class": route_class}
        if details:
            err_details.update(details)
        super().__init__(message, operation="gh_api_write_guard", details=err_details)


class GitHubNotFoundError(GitHubOperationError):
    """Raised when GitHub answers that what it was asked for does not exist (HTTP 404)."""

    error_code = "GITHUB_NOT_FOUND"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "github_request",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, operation=operation, details=details)


class GitHubWorkflowNotFoundError(GitHubNotFoundError):
    """Raised when GitHub answers 404 for the run listing of a workflow: the repository holds no
    workflow of that file name (#10496)."""

    error_code = "GITHUB_WORKFLOW_NOT_FOUND"

    def __init__(self, repo: str, workflow: str) -> None:
        super().__init__(
            f"{repo} has no workflow {workflow}.",
            details={"repo": repo, "workflow": workflow},
        )


class GitHubNotAnIssueError(GitHubNotFoundError):
    """Raised when a number is no issue of the repository that was asked for it: GitHub holds no
    issue with that number there, redirects its read, or answers with another issue (#7337).
    `number` is that number, so a caller that works on many items can leave the one item out."""

    error_code = "GITHUB_NOT_AN_ISSUE"

    def __init__(self, repo: str, number: int, *, operation: str = "github_request") -> None:
        self.number = number
        super().__init__(
            f"#{number} is not an issue of {repo}.",
            operation=operation,
            details={"repo": repo, "number": number},
        )

    def require_issue(self, number: int | None) -> None:
        """Raise this error again unless `number` matches the missing issue (#7363)."""
        if number is None or self.number != number:
            raise self


class GitHubFileNotFoundError(GitHubNotFoundError):
    """Raised when a repository file GitHub was asked for does not exist on that ref."""

    error_code = "GITHUB_FILE_NOT_FOUND"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "repository_file",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, operation=operation, details=details)


class GitHubScopeError(GitHubOperationError):
    """Raised when GitHub refuses a request because the token lacks a scope the endpoint needs."""

    error_code = "GITHUB_SCOPE_MISSING"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "github_request",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            operation=operation,
            details=details,
        )


class GitHubUnreadError(GitHubOperationError):
    """Raised when no answer from GitHub could be read, so what the request did is unknown.

    The cause is no connection, a server error that outlasted the retries, a body that does not
    decode, or a request to another origin that the session refused to send. `is_outage` is true
    for the first two, which end with no change of the request (#12219). A listing past its page cap
    stays unread on each try.
    """

    error_code = "GITHUB_UNREAD"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "github_request",
        details: dict[str, Any] | None = None,
        is_outage: bool = False,
    ) -> None:
        self.is_outage = is_outage
        super().__init__(
            message,
            operation=operation,
            details=details,
        )


class GitHubUnauthenticatedError(GitHubOperationError):
    """Raised when the process has no GitHub identity, or GitHub refused its token (HTTP 401).

    `gh auth token` gives the process no token, or GitHub answers a request made with the one it
    gave with a 401.
    """

    error_code = "GITHUB_UNAUTHENTICATED"

    def __init__(
        self,
        message: str,
        *,
        operation: str = "gh_auth_token",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            operation=operation,
            details=details,
        )


class GitHubRateLimitError(GitHubOperationError, ValueError):
    """Exception raised when GitHub rate limit quota state is broken or unknown and cannot be resolved."""

    error_code = "GITHUB_RATE_LIMIT_UNKNOWN"

    def __init__(
        self,
        message: str,
        *,
        subcommand: str = "core",
        operation: str = "rate_limit_resolve",
        details: dict[str, Any] | None = None,
    ) -> None:
        err_details: dict[str, Any] = {"subcommand": subcommand}
        if details:
            err_details.update({k: _bounded_detail(v) for k, v in details.items()})
        super().__init__(
            message,
            operation=operation,
            details=err_details,
        )
