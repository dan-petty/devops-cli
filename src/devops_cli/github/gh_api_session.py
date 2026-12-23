"""GitHub REST session backed by `gh api`, so hosted runners with an egress proxy still work.

Some GitHub-hosted runners resolve `api.github.com` to `127.0.0.2` behind a local proxy. The
project's `httpx2` client refuses loopback addresses by design (`src/devops_cli/http/egress.py`),
while `gh` routes through `HTTPS_PROXY` and succeeds (#11144, #11148).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from typing import Any, Final
from urllib.parse import urlsplit

from devops_cli.config.defaults import DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS
from devops_cli.exceptions.git import GitHubNotFoundError, GitHubOperationError
from devops_cli.github.error_classifier import classify_gh_failure
from devops_cli.github.rate_limiter import parse_gh_include_output, run_gh

_NEXT_LINK_RE: Final[re.Pattern[str]] = re.compile(r'<([^>]+)>;\s*rel="next"')
_HTTP_404_RE: Final[re.Pattern[str]] = re.compile(r"\bHTTP\s+404\b")


def _endpoint(path: str) -> str:
    """Return `path` without a leading slash, as `gh api` expects."""
    return path.lstrip("/")


def _next_page_path(headers: Mapping[str, str]) -> str | None:
    """Return the relative path and query of the `rel="next"` Link header, or None."""
    link = headers.get("link", "")
    match = _NEXT_LINK_RE.search(link)
    if match is None:
        return None
    parts = urlsplit(match.group(1))
    target = f"{parts.path}?{parts.query}" if parts.query else parts.path
    return _endpoint(target)


def _raise_gh_api_error(returncode: int, stderr: str, endpoint: str) -> None:
    """Raise the matching GitHub error for a failed `gh api` invocation."""
    detail = stderr.strip()
    classified = classify_gh_failure(detail, exit_code=returncode, operation="gh_api")
    if classified is not None:
        raise classified
    message = f"gh api failed for {endpoint} (exit {returncode}): {detail}"
    details = {"endpoint": endpoint, "stderr": stderr}
    if _HTTP_404_RE.search(detail):
        raise GitHubNotFoundError(message, operation="gh_api", details=details)
    raise GitHubOperationError(message, operation="gh_api", details=details)


def _decode_json(raw: str, endpoint: str) -> Any:
    """Decode a JSON answer from `gh api`, raising `GitHubOperationError` when invalid."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GitHubOperationError(
            f"gh api returned invalid JSON for {endpoint}: {exc}",
            operation="gh_api",
            details={"endpoint": endpoint},
        ) from exc


class GhApiSession:
    """Minimal `rest` and lazy `paginate` session backed by `run_gh(['api', ...])`."""

    def rest(
        self,
        method: str,
        path: str,
        *,
        accept: str | None = None,
        body: Any = None,
    ) -> Any:
        """Send one REST request through `gh api` and return its decoded JSON body."""
        endpoint = _endpoint(path)
        args = ["api", "--method", method.upper()]
        if accept:
            args.extend(["-H", f"Accept: {accept}"])
        payload: str | None = None
        if body is not None:
            args.extend(["--input", "-"])
            payload = json.dumps(body)
        args.append(endpoint)
        res = run_gh(
            args,
            input=payload,
            check=False,
            quiet=True,
            timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if res.returncode != 0:
            _raise_gh_api_error(res.returncode, res.stderr, endpoint)
        if not res.stdout.strip():
            return None
        return _decode_json(res.stdout, endpoint)

    def paginate(self, path: str, *, iterable_key: str | None = None) -> Iterator[Any]:
        """Yield items across GitHub REST pages lazily, following `Link: rel=\"next\"`."""
        current: str | None = _endpoint(path)
        seen: set[str] = set()
        while current is not None and current not in seen:
            seen.add(current)
            res = run_gh(
                ["api", "--include", current],
                check=False,
                quiet=True,
                timeout=DEFAULT_GH_SUBPROCESS_TIMEOUT_SECONDS,
            )
            if res.returncode != 0:
                _raise_gh_api_error(res.returncode, res.stderr, current)
            _status, headers, raw_body = parse_gh_include_output(res.stdout)
            data = _decode_json(raw_body, current)
            if iterable_key is not None:
                if not isinstance(data, Mapping) or not isinstance(data.get(iterable_key), list):
                    raise GitHubOperationError(
                        f"gh api response for {current} lacked list field {iterable_key!r}",
                        operation="gh_api",
                        details={"endpoint": current},
                    )
                yield from data[iterable_key]
            else:
                if not isinstance(data, list):
                    raise GitHubOperationError(
                        f"gh api response for {current} was not a JSON list",
                        operation="gh_api",
                        details={"endpoint": current},
                    )
                yield from data
            current = _next_page_path(headers)
