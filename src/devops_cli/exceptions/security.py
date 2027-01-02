"""Security-related exception definitions for devops-cli."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from devops_cli.config.constants import (
    CONST_MSG_KEYRING_UNAVAILABLE,
    CONST_MSG_SSRF_RESOLVES_PRIVATE,
)
from devops_cli.exceptions.base import DevOpsCLIError


class SecurityError(DevOpsCLIError, ValueError):
    """Base exception for all security, policy, and egress violations."""

    error_code = "SECURITY_ERROR"


class SSRFBlockedError(SecurityError):
    """Raised when an outbound HTTP request targets a private or forbidden network IP."""

    error_code = "SSRF_BLOCKED"
    exit_code = 2

    def __init__(
        self,
        target_url: str,
        *,
        reason: str = CONST_MSG_SSRF_RESOLVES_PRIVATE,
        details: dict[str, Any] | None = None,
    ) -> None:
        import httpx2

        from devops_cli.security.sanitizer import mask_uri_credentials

        clean_target = mask_uri_credentials(target_url)
        if clean_target == "<masked-url>":
            msg = f"SSRF blocked: <masked-url> ({reason})"
        else:
            try:
                parsed = httpx2.URL(clean_target)
                scheme_str = f"{parsed.scheme}://" if parsed.scheme else ""
                port_str = f":{parsed.port}" if parsed.port is not None else ""
                path_str = parsed.path or ""
                safe_url = f"{scheme_str}<masked>{port_str}{path_str}"
                msg = f"SSRF blocked: {safe_url} ({reason})"
            except httpx2.InvalidURL:
                clean_target = "<masked-url>"
                msg = f"SSRF blocked: <masked-url> ({reason})"

        bounded_target = clean_target[:256]
        bounded_reason = str(reason)[:256]
        err_details: dict[str, Any] = {"target_url": bounded_target, "reason": bounded_reason}
        if details:
            err_details.update(details)
        super().__init__(
            msg,
            details=err_details,
        )
        self.details["target_url"] = bounded_target


class ResponseTooLargeError(SecurityError):
    """Raised when the body of a response passes the byte cap of its client."""

    error_code = "RESPONSE_TOO_LARGE"


class ScanTargetMissingError(SecurityError):
    """Raised when the target of a file scan does not exist."""

    error_code = "SCAN_TARGET_MISSING"

    def __init__(self, target: Path) -> None:
        super().__init__(
            f"The scan target '{target}' does not exist.",
            details={"target": str(target)},
        )


class ScanReadNoFilesError(SecurityError):
    """Raised when a file scan reads no file under its target."""

    error_code = "SCAN_READ_NO_FILES"

    def __init__(self, target: Path) -> None:
        super().__init__(
            f"The scan read zero files under '{target}'.",
            details={"target": str(target)},
        )


class RepositoriesNotReadError(SecurityError):
    """Raised when a report over several repositories could not read each of them."""

    error_code = "REPOSITORIES_NOT_READ"

    def __init__(self, repositories: Sequence[str]) -> None:
        names = ", ".join(repositories)
        super().__init__(
            f"GitHub did not let this account read: {names}.",
            details={"repositories": names},
        )


class KeyringUnavailableError(SecurityError):
    """Raised when the OS Keyring service is unreachable or uninitialized."""

    error_code = "KEYRING_UNAVAILABLE"
    exit_code = 3

    def __init__(
        self,
        message: str = CONST_MSG_KEYRING_UNAVAILABLE,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            details=details,
        )
