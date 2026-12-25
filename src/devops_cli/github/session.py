"""The process's one GitHub session: one identity that owns its token, quota and pacing (#767).

The identity is gh's login, whatever `gh auth token` prints, looked up once on the first GitHub
call; that command applies GH_TOKEN, then GITHUB_TOKEN, then gh's stored login. A process whose
environment holds a GitHub App's private key acts as that App instead, with an installation token
it mints again before the token expires (ADR 0059). The lookup, the renewal and the pin that gives
every gh and git child the current token live in `core.process`, which does not import `github/`;
an App's session reads the current token from there for each request. Its quota ledger and response
cache are the identity's directory under the cache dir, named by the identity's key: gh's token,
or the App's installation, so each new installation token keeps them. The typed client of its
calls is built here, from the session, and nowhere else.

`rest()` sends a REST request as the identity through gidgethub (#983, ADR 0006), paced and
charged on the same ledger as `run_gh`. `paginate()` reads the items of a REST listing page by
page, and `pages()` gives each of its pages whole; a GET is conditional on the ETag of the
session's last answer for its URL. `github.session_transport` holds the client, the event loop it
runs on, the retry rules and those answers, in memory, and opens them on the first request.

`download()` reads the text of a GitHub API path that answers with a redirect to a file, such as
the log of an Actions job. It is the one path that reads a redirect off the API origin: the API
request carries the session's token, and the download itself is a public request with no
credential.
"""

from __future__ import annotations

import threading
from functools import cached_property
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

import httpx2

from devops_cli.config.constants import CONST_GITHUB_NOREPLY_EMAIL
from devops_cli.config.defaults import (
    DEFAULT_GH_MAX_PAGINATED_PAGES,
    DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS,
)
from devops_cli.core.process import (
    GitHubIdentity,
    github_identity,
    reset_github_token,
)
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.github.error_classifier import listing_past_page_cap
from devops_cli.github.rate_limiter import resolve_identity_cache_dir
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client, request_headers

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from devops_cli.github.client import GitHubClient
    from devops_cli.github.session_transport import RestTransport


class GitHubSession:
    """One GitHub identity: its current token, the login behind it, its ledger directory and its
    client."""

    def __init__(self, identity: GitHubIdentity) -> None:
        self._identity = identity
        self._rest: RestTransport | None = None
        self._rest_lock = threading.Lock()

    def __repr__(self) -> str:
        return f"{type(self).__name__}(cache_dir={self.cache_dir.name!r})"

    @property
    def identity(self) -> GitHubIdentity:
        """Who the session's calls act as."""
        return self._identity

    @property
    def token(self) -> str:
        """The token the session's calls are made with now: gh's token, or the App's current
        installation token."""
        return self._identity.token()

    @property
    def cache_dir(self) -> Path:
        """The identity's directory, which holds its quota ledger and response cache."""
        return resolve_identity_cache_dir(self._identity.key)

    @cached_property
    def login(self) -> str:
        """The identity's login: the App's bot login with no request, or else the account the
        token belongs to, from `GET /user` the first time it is read."""
        if self._identity.login is not None:
            return self._identity.login
        user = self.rest("GET", "/user")
        return str(user["login"])

    @cached_property
    def commit_email(self) -> str:
        """The email GitHub links to the login's account, `<id>+<login>@users.noreply.github.com`,
        with the ID from `GET /users/<login>` the first time it is read. A bot's commits link to
        its App only through this form."""
        account = self.rest("GET", f"/users/{quote(self.login, safe='')}")
        return CONST_GITHUB_NOREPLY_EMAIL.format(account_id=account["id"], login=self.login)

    @cached_property
    def client(self) -> GitHubClient:
        """The typed pull request, file, repository and comment calls, made through this session."""
        return build_github_client(self)

    def rest(
        self,
        method: str,
        path: str,
        *,
        accept: str | None = None,
        body: Any = None,
        token: Callable[[], str] | None = None,
    ) -> Any:
        """Send one request to GitHub's REST API as the session's identity; return its answer.

        JSON comes back as Python values and any other body as text, as `accept` asks for; `body`
        is sent as JSON. When `token` is given, each attempt asks it for a token after the
        attempt's wait and carries it as `Authorization: Bearer <token>` instead of the session's
        installation/user token, so a short-lived one, such as an App's JWT, is not expired when it
        is sent. The request waits its turn on the identity's ledger, which takes the quota GitHub
        reports back, and follows redirects only within GitHub's API origin. A GET is sent with
        `If-None-Match` when the session holds an answer for its URL, and a 304 gives that answer
        back, as a copy. A rate limit, and a read that GitHub fails with a 5xx, are retried; what
        still fails raises the `GitHubOperationError` subclass `github.error_classifier` gives it.
        `download` is the one path that reads a redirect off the API origin, and it sends no
        credential on that hop.
        """
        from devops_cli.github.api_guard import require_preview_write_allowed

        require_preview_write_allowed(method, path, body=body)
        return self._rest_transport().send(method, path, accept=accept, body=body, token=token)

    def download(self, path: str, *, timeout: float = DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS) -> str:
        """The text that the GitHub API path `path` redirects to, such as the log of an Actions job
        (`GET /repos/{owner}/{repo}/actions/jobs/{job_id}/logs`).

        The API request goes through the session's transport with the session's token, and the
        request to its `Location` is a public request with no credential. A path whose answer is no
        redirect, and a failed download, raise `GitHubOperationError`.
        """
        location = self._rest_transport().redirect_location(path)
        try:
            with http_client(EgressLevel.PUBLIC, timeout=timeout, follow_redirects=True) as client:
                response = client.get(location, headers=request_headers())
                response.raise_for_status()
        except httpx2.HTTPStatusError as error:
            raise GitHubOperationError(
                f"GitHub gave no download at {path} (HTTP {error.response.status_code})",
                details={"path": path, "status": error.response.status_code},
            ) from error
        except httpx2.HTTPError as error:
            raise GitHubOperationError(
                f"GitHub gave no download at {path}: {type(error).__name__}",
                details={"path": path},
            ) from error
        return response.text

    def paginate(
        self,
        path: str,
        *,
        iterable_key: str | None = None,
        max_pages: int | None = None,
    ) -> Iterator[Any]:
        """Every item of the REST listing at `path`, one page read at a time as they are asked for.

        A page is a JSON array, or an object holding the array under `iterable_key` (such as
        `check_runs`, `workflow_runs` or `items`); its items come out as one flat sequence. Pages
        follow GitHub's `Link: rel="next"`, by page number or by cursor, within GitHub's API
        origin only; an empty page or one without a next link ends the listing. A consumer that
        stops early sends no further request. A page that holds no list of items raises
        `GitHubUnreadError` naming `path` and the page, and a failed page raises what `rest`
        would, so a listing never ends short without saying so (#1034). A listing still linking
        a next page after `DEFAULT_GH_MAX_PAGINATED_PAGES` pages, read when the listing runs,
        raises `GitHubUnreadError` naming `path` and the cap instead of reading on. A page the
        session holds an answer for is read with `If-None-Match`, and a 304 gives back its items
        and next link; a last page of as many items as its page size is read in full and not kept,
        since its 304 could not show a page added after it (#9193).
        """

        def read(url: str, number: int) -> tuple[list[Any], str | None]:
            return self._rest_transport().page(path, url, number=number, iterable_key=iterable_key)

        for items in self._follow(path, read, max_pages):
            yield from items

    def pages(self, path: str, *, max_pages: int | None = None) -> Iterator[Any]:
        """Each page of the REST listing at `path`, decoded as GitHub sent it, one read at a time
        as they are asked for (#4737).

        A page is whatever GitHub answers: a JSON array, or an object such as a search answer
        that holds the array beside its count. Pages follow `Link: rel="next"` as `paginate`
        follows them, through the same pacing, retries, origin hook, error classes and page cap,
        and each page's request counts on its own. An empty array, or a page without a next
        link, is the last page.
        """

        def read(url: str, number: int) -> tuple[Any, str | None]:
            return self._rest_transport().read_page(path, url, number=number)

        return self._follow(path, read, max_pages)

    def listing_page(
        self, path: str, *, token: Callable[[], str] | None = None
    ) -> tuple[Any, str | None]:
        """One page of the REST listing at `path`, decoded as GitHub sent it, and the URL of its
        `Link: rel="next"` page, or None on the last page.

        The caller reads the next page with the URL it gets, so it can stop at its own cap and
        keep the URL. When `token` is given, each attempt asks it for a token and sends it as the
        Bearer token, as `rest` does. The request has the pacing, the retries, the origin hook and
        the error classes of `pages`.
        """
        return self._rest_transport().read_page(path, path, number=1, token=token)

    @staticmethod
    def _follow[T](
        path: str, read: Callable[[str, int], tuple[T, str | None]], max_pages: int | None
    ) -> Iterator[T]:
        """What `read` gives for each page of the listing at `path`, from the first page to the
        last one it links, raising past the page cap."""
        cap = DEFAULT_GH_MAX_PAGINATED_PAGES if max_pages is None else max_pages
        url: str | None = path
        number = 1
        while url is not None:
            if number > cap:
                raise listing_past_page_cap(path=path, max_pages=cap)
            page, url = read(url, number)
            yield page
            number += 1

    def close(self) -> None:
        """Close the session's client, cancel its requests in flight, stop the loop they ran on
        and drop the answers it kept for conditional requests; the next `rest` opens them again.
        A transport left open is closed when it is garbage-collected or at interpreter exit."""
        with self._rest_lock:
            transport, self._rest = self._rest, None
        if transport is not None:
            transport.close()

    def _rest_transport(self) -> RestTransport:
        """The session's REST transport, opened on the first request."""
        from devops_cli.github.session_transport import RestTransport

        with self._rest_lock:
            if self._rest is None:
                self._rest = RestTransport(self._identity)
            return self._rest


_SESSIONS: dict[GitHubIdentity, GitHubSession] = {}
_SESSION_LOCK = threading.Lock()


def get_github_session() -> GitHubSession:
    """The session of the process's GitHub identity, raising the unauthenticated error without one.

    A change of non-renewing token replaces and closes the old session, while renewing App
    installations each keep their own session so concurrent owner workers keep their transports and
    conditional caches (#5327).
    """
    identity = github_identity()
    replaced: list[GitHubSession] = []
    with _SESSION_LOCK:
        if not identity.renews:
            stale = [key for key in _SESSIONS if key != identity]
        else:
            stale = [key for key in _SESSIONS if not key.renews]
        for key in stale:
            replaced.append(_SESSIONS.pop(key))
        current = _SESSIONS.get(identity)
        if current is None:
            current = GitHubSession(identity)
            _SESSIONS[identity] = current
    for session in replaced:
        session.close()
    return current


def reset_github_session() -> None:
    """Close and forget each cached session and its token, so the next GitHub call resolves the
    identity again."""
    with _SESSION_LOCK:
        sessions = list(_SESSIONS.values())
        _SESSIONS.clear()
    for session in sessions:
        session.close()
    reset_github_token()


def build_github_client(session: Any) -> GitHubClient:
    """Build a `GitHubClient` backed by `session` (the single construction site in `src/`)."""
    from devops_cli.github.client import GitHubClient

    return GitHubClient(session)
