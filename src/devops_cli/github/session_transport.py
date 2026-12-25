"""The GitHub session's REST transport: gidgethub over one httpx2 client in one anyio portal (#983).

gidgethub builds each request and decodes each answer; its httpx2 adapter sends them through an
`httpx2.AsyncClient` the HTTP entry point builds at the public egress level. That client follows redirects
and runs one request hook, `refuse_other_origins`, before the first request and before every hop,
so the session's token goes to GitHub's API origin and nowhere else. An async client is bound to
the event loop it first runs on, so the transport owns one anyio blocking portal and every
synchronous caller's request runs on that portal's loop.

`SessionGitHubAPI._request` paces each attempt on the ledger of the session's own identity, as
`run_gh` paces `gh api <path>`, sends it with the identity's token, which a GitHub App mints
again before it expires, or with the caller's own bearer token, and charges the quota the answer
reports to the resource GitHub names. It asks for either token after the attempt's wait.
gidgethub's `handle_rate_limit_error` hook retries a rate limit, and a request GitHub failed
with a 5xx when it is safe to send again (a GET, PATCH, PUT or DELETE, #9193), up to `DEFAULT_GH_MAX_RETRIES` times, waiting what the ledger's `retry_delay` gives;
a rate limit's wait holds every request of the identity, from any thread, until it ends, also
when the request is not sent again (#2474, #2523).
A POST that got a 5xx may have created its thing, so it is not sent again. `_request` sends a GET
again when its connection is lost or fails to connect before its answer is read. The lost
connections are `httpx2.RemoteProtocolError`, `httpx2.ReadError`, `httpx2.WriteError`,
`httpx2.ConnectError` and `httpx2.ConnectTimeout`. The session waits the ledger's delay from the
read floor, then sends the GET again, up to `DEFAULT_GH_MAX_RETRIES` times. A lost write is not
sent again, because GitHub may have applied it. Each gidgethub attempt has its own budget of these
resends, so one GET sends at most nine requests (#3506). The session does not retry a read timeout
or a refused origin. Every use of the
ledger runs in a worker thread, since its
lock may be held through another thread's quota refresh. What still fails is raised as the error
`github.error_classifier` names for it.

A GET is conditional (#983): gidgethub keeps each GET's answer with its ETag in the transport's
bounded LRU store, `DEFAULT_GH_SESSION_ETAG_CACHE_SIZE` answers and `DEFAULT_GH_SESSION_ETAG_CACHE_BYTES`
bytes in memory, and sends the next GET
of that URL with `If-None-Match`; a 304 gives back the stored answer. Each attempt, a 304 too, is
still paced and charged by `_request`, retried by the same hook and sent through the same origin
hook, and a stored page is still checked by `listed_items`. Every GET's answer is handed out as a
copy, so no caller changes a stored one. GitHub's ETag covers a page's body only and its 304
carries no `Link`, so a last page of as many items as its page size is read in full and not kept:
an item added after a full last page goes to a next page and leaves that page's ETag as it was.
A shorter last page is kept, since a new item changes its body (#9193).

A transport is closed by `close()`, when it is garbage-collected, or at interpreter exit, while
the portal's thread can still run; closing cancels the requests still in flight and drops its
stored answers.
"""

from __future__ import annotations

import copy
import json
import logging
import time
import weakref
from collections.abc import Awaitable, Callable, Mapping
from concurrent.futures import CancelledError
from contextlib import ExitStack
from contextvars import ContextVar
from functools import partial
from typing import Any, Final
from urllib.parse import parse_qs, quote, urlsplit

import anyio
import anyio.to_thread
import httpx2
from anyio.from_thread import start_blocking_portal
from cachetools import LRUCache
from gidgethub import HTTPException, RedirectionException, sansio
from gidgethub.httpx import GitHubAPI

from devops_cli.config.constants import (
    CONST_GH_API_SUBCOMMAND,
    CONST_GITHUB_API_VERSION,
    CONST_GITHUB_DEFAULT_PAGE_SIZE,
    CONST_GITHUB_DIFF_MEDIA_TYPE,
    CONST_GITHUB_HEADER_API_VERSION,
    CONST_GITHUB_USER_AGENT,
    CONST_URI_TEMPLATE_EXPRESSION_DELIMITERS,
    CONST_URL_GITHUB_API_BASE,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_MAX_RETRIES,
    DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS,
    DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS,
    DEFAULT_GH_SESSION_ETAG_CACHE_BYTES,
    DEFAULT_GH_SESSION_ETAG_CACHE_SIZE,
    DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS,
)
from devops_cli.core.process import GitHubIdentity
from devops_cli.exceptions.base import DevOpsCLIError
from devops_cli.exceptions.git import GitHubRateLimitError, GitHubUnreadError
from devops_cli.github.error_classifier import (
    classify_http_error,
    is_rate_limited,
    is_server_error,
    refused_retry,
    retry_after_seconds,
    unlisted_page,
    unread_after_close,
)
from devops_cli.github.rate_limiter import (
    count_request,
    gh_request_is_paced,
    gh_request_resource,
    identity_rate_limiter,
    parse_rate_limit_headers,
)
from devops_cli.github.request_classifier import (
    GitHubRequest,
    describe_session_request,
    is_safe_to_resend,
    is_write_request,
)
from devops_cli.github.request_scope import request_labels
from devops_cli.http.client import ClientOptions, request_timeout
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import async_http_client

logger = logging.getLogger(__name__)

_API_ORIGIN: Final[httpx2.Origin] = httpx2.URL(CONST_URL_GITHUB_API_BASE).origin

# What leaves a request without an answer to read: no connection or no complete response
# (httpx2), and an answer that does not decode (ValueError, LookupError; see the classifier).
_UNREAD: Final = (httpx2.HTTPError, ValueError, LookupError)

# The connection errors after which a GET is sent again (#3506, #5805). A connection that ended or failed
# after the request went out, a request that did not go out whole, and a connect failure
# (ConnectError, ConnectTimeout) are in it. A read timeout and a local protocol error are not.
_LOST_CONNECTION: Final = (
    httpx2.RemoteProtocolError,
    httpx2.ReadError,
    httpx2.WriteError,
    httpx2.ConnectError,
    httpx2.ConnectTimeout,
)

# A path's template delimiters, percent-encoded, so gidgethub's expansion keeps them as text.
_LITERAL_PATH: Final = str.maketrans(
    {c: quote(c) for c in CONST_URI_TEMPLATE_EXPRESSION_DELIMITERS}
)

# What gidgethub stores for a GET it may send again conditionally: the answer's ETag, its
# Last-Modified, its decoded body, and the `rel="next"` link it carried.
type StoredAnswer = tuple[str | None, str | None, Any, str | None]


def _answer_bytes(answer: StoredAnswer) -> int:
    """The size of one stored answer: the length of its text, or of its encoded JSON for a
    decoded value (#4116). A diff has no size bound on GitHub's side, so the count of answers
    alone does not bound the memory of the store."""
    body = answer[2]
    if body is None:
        return 0
    if isinstance(body, str):
        return len(body)
    return len(json.dumps(body, separators=(",", ":")))


class _AnswerStore(LRUCache[str, StoredAnswer]):
    """The LRU store of a session's answers, bounded by bytes and by count (#4116).

    Each answer counts at least `budget // DEFAULT_GH_SESSION_ETAG_CACHE_SIZE` bytes, so the count
    bound holds too. The answer read longest ago goes first. An answer larger than the whole
    budget is not stored: `LRUCache` refuses it with a `ValueError`, and the read that got it
    must still return it.
    """

    def __init__(self, budget: int) -> None:
        floor = budget // DEFAULT_GH_SESSION_ETAG_CACHE_SIZE
        super().__init__(maxsize=budget, getsizeof=lambda answer: max(_answer_bytes(answer), floor))

    def __setitem__(self, key: str, value: StoredAnswer) -> None:
        try:
            super().__setitem__(key, value)
        except ValueError:
            self.pop(key, None)


def _origin_text(origin: httpx2.Origin) -> str:
    """An origin as `scheme://host:port`."""
    return f"{origin.scheme}://{origin.host}:{origin.port}"


async def refuse_other_origins(request: httpx2.Request) -> None:
    """Refuse a request, or a redirect hop, to any origin but GitHub's API's, before it is sent.

    httpx2 compares origins as scheme, lower-cased host and effective port, so another host,
    another port, userinfo naming GitHub and a scheme downgrade are all another origin.
    """
    origin = request.url.origin
    if origin == _API_ORIGIN:
        return
    raise GitHubUnreadError(
        f"The GitHub session sends requests only to {_origin_text(_API_ORIGIN)} and refused one "
        f"to {_origin_text(origin)}",
        details={
            "origin": _origin_text(origin),
            "path": request.url.path,
        },
    )


def session_client() -> httpx2.AsyncClient:
    """The session's client from the HTTP entry point at the public level, following redirects
    under the origin hook and pinning the REST API version. It connects within
    `DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS`, a public-internet bound, and waits at most
    `DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS` for each read, because GitHub ends a REST request
    after 10 s. A read that fails by its timeout is not retried."""
    options: ClientOptions = {
        "follow_redirects": True,
        "headers": {CONST_GITHUB_HEADER_API_VERSION: CONST_GITHUB_API_VERSION},
        "event_hooks": {"request": [refuse_other_origins]},
    }
    timeout = request_timeout(
        connect=DEFAULT_GH_SESSION_CONNECT_TIMEOUT_SECONDS,
        read=DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS,
    )
    return async_http_client(EgressLevel.PUBLIC, timeout=timeout, **options)


def _gh_api_command(url: str) -> list[str]:
    """The `gh api` command that sends what a request to `url` sends, as `run_gh` classifies it."""
    return [CONST_GH_API_SUBCOMMAND, httpx2.URL(url).path]


def pace_request(
    method: str, url: str, identity: str, body: bytes = b""
) -> tuple[str, dict[str, str] | None]:
    """Wait for the request's turn on the ledger of the identity `identity` names, as `run_gh`
    waits for `gh api <path>`. A write waits as a write, and `body` tells whether a GraphQL request
    is one (#11288). Return the rate-limit resource that the request spends, and for a paced
    request the labels of its request scope, read in this thread (#3497)."""
    command = _gh_api_command(url)
    resource = gh_request_resource(command)
    if not gh_request_is_paced(command):
        return resource, None
    is_mutation = is_write_request(describe_session_request(method, command[1], body))
    identity_rate_limiter(identity).acquire(subcommand=resource, is_mutation=is_mutation)
    return resource, request_labels()


def charge_response(headers: Mapping[str, str], resource: str, identity: str) -> None:
    """Record the quota an answer reports on the ledger of the identity `identity` names, for the
    resource GitHub names or else the one the request was paced on."""
    metrics = parse_rate_limit_headers(headers)
    remaining = metrics.get("remaining")
    limit = metrics.get("limit")
    used = metrics.get("used")
    reset_epoch = metrics.get("reset_epoch")
    if all(val is None for val in (remaining, limit, used, reset_epoch)):
        return
    identity_rate_limiter(identity).update_quota(
        metrics.get("resource") or resource,
        remaining=remaining,
        limit=limit,
        used=used,
        reset_epoch=reset_epoch,
    )


def _is_retried(error: HTTPException, method: str, path: str) -> bool:
    """A rate limit is retried whatever the method, since GitHub did not act on it; a 5xx only for
    a request that is safe to send again (#9193): a read, or a PATCH, PUT or DELETE that sets or
    removes the same state twice. A POST is not, since GitHub may have created what it failed to
    answer."""
    if is_rate_limited(error):
        return True
    return is_server_error(error) and is_safe_to_resend(GitHubRequest(method, path))


def retry_wait(
    error: HTTPException, *, method: str, url: str, attempt: int, identity: str
) -> float | None:
    """The wait before sending a failed request again, recorded as a throttle on the identity's
    ledger, or None when it is not sent again: a failure that is not retried, or any failure after
    `DEFAULT_GH_MAX_RETRIES` retries. A 5xx waits from a shorter floor than a rate limit. A rate
    limit's wait holds every request of the identity, from any thread, until it ends. The last
    rate limit holds them too, because GitHub asked for that wait with no request (#2474, #2523).
    Raises GitHubRateLimitError, naming the request, for a wait past `max_rate_limit_wait`."""
    command = _gh_api_command(url)
    if not _is_retried(error, method, command[1]):
        return None
    rate_limited = is_rate_limited(error)
    sent_again = attempt <= DEFAULT_GH_MAX_RETRIES
    if not (sent_again or rate_limited):
        return None
    floor = None if rate_limited else DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS
    limiter = identity_rate_limiter(identity)
    try:
        wait = limiter.retry_delay(
            retry_after_seconds(error),
            attempt=attempt,
            subcommand=gh_request_resource(command),
            floor=floor,
        )
    except GitHubRateLimitError as refusal:
        raise refused_retry(refusal, error, method=method, path=command[1]) from refusal
    if rate_limited:
        limiter.hold_requests(wait)
    if not sent_again:
        return None
    limiter.record_throttle(wait, resource=gh_request_resource(command))
    return wait


def lost_connection_wait(
    error: httpx2.TransportError, *, method: str, url: str, attempt: int, identity: str
) -> float | None:
    """Return the wait before a lost GET is sent again, or None when it is not sent again. The
    wait is recorded as a throttle on the identity's ledger. A write is not sent again, because
    GitHub may have applied it. A GET is not sent again after `DEFAULT_GH_MAX_RETRIES` resends.
    The wait is the ledger's delay from the read floor, as a read's 5xx waits. Raises
    GitHubRateLimitError, naming the request, for a wait past `max_rate_limit_wait`."""
    if method != "GET" or attempt > DEFAULT_GH_MAX_RETRIES:
        return None
    command = _gh_api_command(url)
    resource = gh_request_resource(command)
    limiter = identity_rate_limiter(identity)
    try:
        wait = limiter.retry_delay(
            None,
            attempt=attempt,
            subcommand=resource,
            floor=DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS,
        )
    except GitHubRateLimitError as refusal:
        raise refused_retry(refusal, error, method=method, path=command[1]) from refusal
    limiter.record_throttle(wait, resource=resource)
    return wait


_OVERRIDE_BEARER_TOKEN: ContextVar[Callable[[], str] | None] = ContextVar(
    "github_request_bearer_token", default=None
)

# Set while one request reads a redirect instead of following it: `GitHubSession.download` reads
# the `Location` of a job-log redirect, which leaves the API origin that the client refuses.
_NO_REDIRECT: ContextVar[bool] = ContextVar("github_request_no_redirect", default=False)


class SessionGitHubAPI(GitHubAPI):
    """gidgethub's httpx2 adapter, paced, charged and retried on its identity's ledger, and sent
    with the identity's token."""

    def __init__(self, client: httpx2.AsyncClient, identity: GitHubIdentity) -> None:
        self._stored = _AnswerStore(DEFAULT_GH_SESSION_ETAG_CACHE_BYTES)
        super().__init__(
            client,
            CONST_GITHUB_USER_AGENT,
            cache=self._stored,
            base_url=CONST_URL_GITHUB_API_BASE,
        )
        self._identity = identity

    def _pace(self, method: str, url: str, body: bytes) -> tuple[str, dict[str, str] | None]:
        """Wait for the attempt's turn on the ledger. Return the resource it spends, and the
        labels that count it, or None when it is not paced."""
        return pace_request(method, url, self._identity.key, body)

    async def _request(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes = b""
    ) -> tuple[int, Mapping[str, str], bytes]:
        """Send one attempt once the ledger allows it, with the current token. Count the attempt
        with the status of its answer, or `none` when it gets no answer, a refused token included.
        Charge what the answer reports. A GET whose connection is lost is paced, counted and sent
        again, after the ledger's wait, while `_resend_after_lost` allows it.

        The pacing wait may run until the quota resets, so a close does not wait it out. A GitHub
        App's token is minted again here, when it nears its expiry, after the attempt is paced. A
        caller's own bearer token, such as the App's JWT, is asked for here too, for each attempt:
        a wait can outlast it, and GitHub refuses an expired one with 401 (#7911).
        """
        attempt = 1
        while True:
            resource, labels = await anyio.to_thread.run_sync(
                self._pace, method, url, body, abandon_on_cancel=True
            )
            status: int | None = None
            req_start: float | None = None
            try:
                bearer = _OVERRIDE_BEARER_TOKEN.get()
                scheme, lookup = (
                    ("token", self._identity.token) if bearer is None else ("Bearer", bearer)
                )
                token = await anyio.to_thread.run_sync(lookup, abandon_on_cancel=True)
                sent = {**headers, "authorization": f"{scheme} {token}"}
                req_start = time.perf_counter()
                response = await self._client.request(
                    method,
                    url,
                    headers=dict(sent),
                    content=body,
                    follow_redirects=not _NO_REDIRECT.get(),
                )
                answer: tuple[int, Mapping[str, str], bytes] = (
                    response.status_code,
                    response.headers,
                    response.content,
                )
                status = answer[0]
            except _LOST_CONNECTION as error:
                if not await self._resend_after_lost(
                    error, method=method, url=url, attempt=attempt
                ):
                    raise
                attempt += 1
                continue
            finally:
                if labels is not None:
                    method_upper = method.upper()
                    count_request(resource, method_upper, status, labels)
                    if req_start is not None:
                        from devops_cli.telemetry.instruments import (
                            GITHUB_SESSION_REQUEST_SECONDS,
                            emit,
                        )

                        emit(
                            GITHUB_SESSION_REQUEST_SECONDS,
                            max(0.0, time.perf_counter() - req_start),
                            {
                                "resource": resource,
                                "method": method_upper,
                                "row": labels["row"],
                            },
                        )
            self._last_body_empty = (answer[2] == b"") and bool(answer[1].get("content-type"))
            await anyio.to_thread.run_sync(charge_response, answer[1], resource, self._identity.key)
            return answer

    async def _resend_after_lost(
        self, error: httpx2.TransportError, *, method: str, url: str, attempt: int
    ) -> bool:
        """Wait the ledger's delay before a lost GET is sent again, and log the wait. Return False
        when the request is not sent again, so its lost connection raises."""
        wait = await anyio.to_thread.run_sync(
            partial(
                lost_connection_wait,
                error,
                method=method,
                url=url,
                attempt=attempt,
                identity=self._identity.key,
            )
        )
        if wait is None:
            return False
        logger.info(
            "GitHub lost the connection of %s %s on attempt %d (%s); retrying in %.2fs",
            method,
            httpx2.URL(url).path,
            attempt,
            type(error).__name__,
            wait,
        )
        await self.sleep(wait)
        return True

    async def sleep(self, seconds: float) -> None:
        """Wait on the portal's loop, so other requests keep running."""
        await anyio.sleep(seconds)

    async def handle_rate_limit_error(
        self, *, method: str, url: str, exception: HTTPException, attempt: int
    ) -> bool:
        """Wait and retry a rate limit, or a read's 5xx, up to `DEFAULT_GH_MAX_RETRIES` times. The
        last rate limit is not retried, but its wait still holds the identity's requests."""
        wait = await anyio.to_thread.run_sync(
            partial(
                retry_wait,
                exception,
                method=method,
                url=url,
                attempt=attempt,
                identity=self._identity.key,
            )
        )
        if wait is None:
            return False
        logger.info(
            "[RateLimit] GitHub answered %s %s with HTTP %d on attempt %d; retrying in %.2fs",
            method,
            httpx2.URL(url).path,
            exception.status_code,
            attempt,
            wait,
        )
        await self.sleep(wait)
        return True

    async def send(
        self,
        method: str,
        path: str,
        *,
        accept: str | None,
        body: Any,
        token: Callable[[], str] | None = None,
    ) -> Any:
        """One REST request's decoded answer: JSON as Python values, any other body as text."""
        answer, _ = await self._exchange(method, path, path, accept=accept, body=body, token=token)
        return answer

    async def redirect_location(self, path: str) -> str:
        """The `Location` that GitHub answers for a GET to `path` with a redirect, sent on the API
        origin with the session's token and with no redirect followed.

        A path whose answer is no redirect, and a request that fails, raise the
        `GitHubOperationError` of `github.error_classifier`."""
        reset = _NO_REDIRECT.set(True)
        try:
            await self._make_request(
                "GET", path.translate(_LITERAL_PATH), None, b"", sansio.accept_format()
            )
        except RedirectionException as error:
            location = str(error.headers.get("location") or "").strip()
            if location:
                return location
            raise classify_http_error(error, method="GET", path=path) from error
        except DevOpsCLIError:
            raise
        except (HTTPException, *_UNREAD) as error:
            raise classify_http_error(error, method="GET", path=path) from error
        finally:
            _NO_REDIRECT.reset(reset)
        raise GitHubUnreadError(f"GitHub gave no redirect for GET {path}", details={"path": path})

    async def page(
        self, endpoint: str, url: str, *, number: int, iterable_key: str | None
    ) -> tuple[list[Any], str | None]:
        """Page `number` of the listing at `endpoint`, read from `url`: its items, and the URL of
        the next page, which an empty page or one without `rel="next"` has none of."""
        answer, more = await self.read_page(endpoint, url, number=number)
        items = listed_items(answer, path=endpoint, page=number, iterable_key=iterable_key)
        return items, (more if items else None)

    async def read_page(
        self,
        endpoint: str,
        url: str,
        *,
        number: int,
        token: Callable[[], str] | None = None,
    ) -> tuple[Any, str | None]:
        """Page `number` of the listing at `endpoint`, read from `url`, decoded as GitHub sent
        it, and the URL of the next page, which an empty array or a page without `rel="next"`
        has none of. A full last page, one that links no next page, is read in full and not kept:
        an answer a `rest` GET stored for its URL is dropped before the read, and the page's own
        after it.
        A `token` is asked for on each attempt and sent as the Bearer token."""
        self._forget_last_page(url)
        answer, more = await self._exchange("GET", endpoint, url, page=number, token=token)
        self._forget_last_page(url)
        return answer, (None if answer == [] else more)

    async def _exchange(
        self,
        method: str,
        path: str,
        url: str,
        *,
        accept: str | None = None,
        body: Any = None,
        page: int | None = None,
        token: Callable[[], str] | None = None,
    ) -> tuple[Any, str | None]:
        """One request to `url`, on behalf of `path` (and its `page`): the decoded answer and the
        `rel="next"` link GitHub sent with it, or the error the classifier names. A GET's answer
        is a copy of the one stored for its next conditional request."""
        from devops_cli.github.api_guard import require_preview_write_allowed

        require_preview_write_allowed(method, path, body=body)
        token_reset = _OVERRIDE_BEARER_TOKEN.set(token) if token is not None else None
        try:
            answer, more, _ = await self._make_request(
                method,
                url.translate(_LITERAL_PATH),
                None,
                b"" if body is None else body,
                accept or sansio.accept_format(),
            )
            if (
                answer is None
                and getattr(self, "_last_body_empty", False)
                and accept == CONST_GITHUB_DIFF_MEDIA_TYPE
            ):
                answer = ""
        except DevOpsCLIError:
            raise
        except (HTTPException, *_UNREAD) as error:
            raise classify_http_error(error, method=method, path=path, page=page) from error
        finally:
            if token_reset is not None:
                _OVERRIDE_BEARER_TOKEN.reset(token_reset)
        return (copy.deepcopy(answer) if method == "GET" else answer), more

    def _forget_last_page(self, url: str) -> None:
        """Drop the answer stored for `url` when it is a full last page: it linked no next page
        and holds as many items as the page size of the URL. GitHub's ETag covers a page's body
        only and its 304 carries no `Link`, so the 304 of a full page could not show a next page
        added since. A shorter page stays: a new item goes into its body and changes its ETag
        (#9193)."""
        filled_url = sansio.format_url(url.translate(_LITERAL_PATH), None, base_url=self.base_url)
        match self._stored.get(filled_url):
            case (_, _, body, None) if _item_count(body) >= _page_size(url):
                del self._stored[filled_url]


def _page_size(url: str) -> int:
    """The page size of a listing URL: its `per_page`, or the default of GitHub when it has none
    or none that reads as a number above 0."""
    values = parse_qs(urlsplit(url).query).get("per_page", [])
    size = int(values[-1]) if values and values[-1].isdecimal() else 0
    return size or CONST_GITHUB_DEFAULT_PAGE_SIZE


def _item_count(body: Any) -> int:
    """The items on a stored page: the array itself, or the longest array that an object holds
    (`check_runs`, `workflow_runs`, `items`), or 0 for any other body."""
    if isinstance(body, list):
        return len(body)
    if isinstance(body, dict):
        return max((len(v) for v in body.values() if isinstance(v, list)), default=0)
    return 0


def listed_items(answer: Any, *, path: str, page: int, iterable_key: str | None) -> list[Any]:
    """The items on one page of a listing: the page itself when it is a JSON array, or the array
    it holds under `iterable_key` (`check_runs`, `workflow_runs`, `items`). Anything else, such
    as an HTML page, an error object or a missing body, raises `GitHubUnreadError`, so a string's
    characters or an object's keys are never read as items (#1034)."""
    if iterable_key is None:
        items = answer
    else:
        items = answer.get(iterable_key) if isinstance(answer, dict) else None
    if not isinstance(items, list):
        raise unlisted_page(answer, path=path, page=page, iterable_key=iterable_key)
    return items


class RestTransport:
    """One identity's REST transport: an anyio portal, the client on its loop and gidgethub.

    It is closed once: by `close()`, when it is garbage-collected, or at interpreter exit, while
    the portal's daemon thread still runs. Left to the shutdown of the portal's own context, the
    interpreter would wait forever on a thread that no longer runs.
    """

    def __init__(self, identity: GitHubIdentity) -> None:
        with ExitStack() as resources:
            portal = resources.enter_context(start_blocking_portal())
            resources.callback(portal.call, portal.stop, True)
            client = session_client()
            resources.callback(portal.call, client.aclose)
            self._portal = portal
            self._api = SessionGitHubAPI(client, identity)
            self._close = weakref.finalize(self, resources.pop_all().close)

    def send(
        self,
        method: str,
        path: str,
        *,
        accept: str | None = None,
        body: Any = None,
        token: Callable[[], str] | None = None,
    ) -> Any:
        """Send one request on the portal's loop and wait for its decoded answer.

        A request the transport's close stopped raises `GitHubUnreadError`.
        """
        return self._call(
            method,
            path,
            partial(self._api.send, method, path, accept=accept, body=body, token=token),
        )

    def page(
        self, endpoint: str, url: str, *, number: int, iterable_key: str | None = None
    ) -> tuple[list[Any], str | None]:
        """Read one page of the listing at `endpoint` on the portal's loop: its items and the
        next page's URL, or None after the last page."""
        read = partial(self._api.page, endpoint, url, number=number, iterable_key=iterable_key)
        result: tuple[list[Any], str | None] = self._call("GET", endpoint, read)
        return result

    def redirect_location(self, path: str) -> str:
        """The `Location` that GitHub answers for a GET to `path` on the portal's loop, with the
        session's token and with no redirect followed."""
        location: str = self._call("GET", path, partial(self._api.redirect_location, path))
        return location

    def read_page(
        self,
        endpoint: str,
        url: str,
        *,
        number: int,
        token: Callable[[], str] | None = None,
    ) -> tuple[Any, str | None]:
        """Read one page of the listing at `endpoint` on the portal's loop: the page decoded as
        GitHub sent it, and the next page's URL, or None after the last page. A `token` is sent
        as the Bearer token of each attempt."""
        read = partial(self._api.read_page, endpoint, url, number=number, token=token)
        result: tuple[Any, str | None] = self._call("GET", endpoint, read)
        return result

    def _call(self, method: str, path: str, request: Callable[[], Awaitable[Any]]) -> Any:
        """Run `request` on the portal's loop and wait for it; a request the transport's close
        stopped raises `GitHubUnreadError`."""
        try:
            return self._portal.call(request)
        except DevOpsCLIError:
            raise
        except (RuntimeError, CancelledError) as error:
            if self._close.alive:
                raise
            raise unread_after_close(method=method, path=path) from error

    def close(self) -> None:
        """Close the client on the portal's loop, cancel what is still in flight, and stop the
        loop and its thread."""
        self._close()
