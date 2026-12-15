"""Cluster-private read-only roadmap Service API router (#4586, ADR 0029)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Annotated, Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from opentelemetry import trace
from pydantic import BaseModel, Field

from devops_cli.github.repo_ref import RepoRef
from devops_cli.server.roadmap_reader import (
    ClaimSummary,
    HealthSnapshot,
    InstallationBudget,
    ItemSummary,
    RepoSummary,
    RoadmapReader,
    ValkeyReadError,
)

logger = logging.getLogger(__name__)

_API_PREFIX: Final[str] = "/api/v1/roadmap"
_DEFAULT_LIMIT: Final[int] = 50
_MAX_LIMIT: Final[int] = 100


class HealthResponse(BaseModel):
    """Envelope returned by `GET /api/v1/roadmap/health`."""

    as_of: str
    links: dict[str, str] = Field(default_factory=dict)
    health: HealthSnapshot


class ReposResponse(BaseModel):
    """Paginated envelope returned by `GET /api/v1/roadmap/repos`."""

    as_of: str
    links: dict[str, str] = Field(default_factory=dict)
    repos: list[RepoSummary]
    cursor: str | None = None
    limit: int = _DEFAULT_LIMIT


class ItemsResponse(BaseModel):
    """Paginated envelope returned by `GET /api/v1/roadmap/repos/{owner}/{name}/items`."""

    as_of: str
    links: dict[str, str] = Field(default_factory=dict)
    items: list[ItemSummary]
    cursor: str | None = None
    limit: int = _DEFAULT_LIMIT


class ItemResponse(BaseModel):
    """Envelope returned by `GET /api/v1/roadmap/repos/{owner}/{name}/items/{number}`."""

    as_of: str
    links: dict[str, str] = Field(default_factory=dict)
    item: ItemSummary


class ClaimsResponse(BaseModel):
    """Paginated envelope returned by `GET /api/v1/roadmap/claims`."""

    as_of: str
    links: dict[str, str] = Field(default_factory=dict)
    claims: list[ClaimSummary]
    cursor: str | None = None
    limit: int = _DEFAULT_LIMIT


class BudgetsResponse(BaseModel):
    """Envelope returned by `GET /api/v1/roadmap/budgets`."""

    as_of: str
    links: dict[str, str] = Field(default_factory=dict)
    budgets: list[InstallationBudget]


def _encode_cursor(key: Any) -> str:
    raw = json.dumps({"k": key}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> Any:
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=422, detail="Invalid pagination cursor") from exc
    if not isinstance(data, dict) or "k" not in data:
        raise HTTPException(status_code=422, detail="Invalid pagination cursor")
    return data["k"]


def _paginate[T](
    items: Sequence[T],
    *,
    key_fn: Callable[[T], Any],
    cursor: str | None,
    limit: int,
) -> tuple[list[T], str | None]:
    ordered = sorted(items, key=key_fn)
    if cursor is not None:
        after_key = _decode_cursor(cursor)
        ordered = [item for item in ordered if key_fn(item) > after_key]
    page = list(ordered[:limit])
    next_cursor = _encode_cursor(key_fn(page[-1])) if len(ordered) > limit and page else None
    return page, next_cursor


def _page_links(
    base_path: str, *, cursor: str | None, next_cursor: str | None, limit: int
) -> dict[str, str]:
    self_params: dict[str, Any] = {"limit": limit}
    if cursor is not None:
        self_params["cursor"] = cursor
    links = {"self": f"{base_path}?{urlencode(self_params)}"}
    if next_cursor is not None:
        links["next"] = f"{base_path}?{urlencode({'limit': limit, 'cursor': next_cursor})}"
    return links


def _extract_bearer(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Unauthorized")
    return token.strip()


def _verify_bearer_token(presented: str, tokens: Mapping[str, str]) -> str:
    """Compare SHA-256 digests in constant time across every configured token without short-circuiting."""
    if not tokens:
        raise HTTPException(status_code=401, detail="Unauthorized")
    presented_digest = hashlib.sha256(presented.encode("utf-8")).digest()
    matched_name: str | None = None
    for name, secret in tokens.items():
        stored_digest = hashlib.sha256(secret.encode("utf-8")).digest()
        if hmac.compare_digest(presented_digest, stored_digest):
            matched_name = name
    if matched_name is None:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return matched_name


def _parse_repo_ref(owner: str, name: str) -> RepoRef:
    try:
        return RepoRef(f"{owner}/{name}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid repository reference: {exc}") from exc


def _as_of(clock: Callable[[], datetime]) -> str:
    moment = clock()
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat()


def _read_or_503[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except (ValkeyReadError, ConnectionError, OSError) as exc:
        raise HTTPException(status_code=503, detail="Roadmap state store unavailable") from exc


def _request_reader(request: Request) -> RoadmapReader:
    """Resolve the active `RoadmapReader` from `request.app.state.roadmap_reader`."""
    reader: RoadmapReader = request.app.state.roadmap_reader
    return reader


def _register_collection_routes(
    router: APIRouter,
    *,
    resolve: Callable[[RoadmapReader], RoadmapReader],
    clock: Callable[[], datetime],
) -> None:
    @router.get("/repos", response_model=ReposResponse)
    def get_repos(
        reader: Annotated[RoadmapReader, Depends(_request_reader)],
        cursor: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=_MAX_LIMIT)] = _DEFAULT_LIMIT,
    ) -> ReposResponse:
        all_repos = _read_or_503(lambda: resolve(reader).list_repos())
        page, next_cursor = _paginate(
            all_repos, key_fn=lambda r: r.repo, cursor=cursor, limit=limit
        )
        return ReposResponse(
            as_of=_as_of(clock),
            links=_page_links(
                f"{_API_PREFIX}/repos", cursor=cursor, next_cursor=next_cursor, limit=limit
            ),
            repos=page,
            cursor=next_cursor,
            limit=limit,
        )

    @router.get("/repos/{owner}/{name}/items", response_model=ItemsResponse)
    def get_repo_items(
        owner: str,
        name: str,
        reader: Annotated[RoadmapReader, Depends(_request_reader)],
        cursor: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=_MAX_LIMIT)] = _DEFAULT_LIMIT,
    ) -> ItemsResponse:
        ref = _parse_repo_ref(owner, name)
        all_items = _read_or_503(lambda: resolve(reader).list_items(ref.key))
        page, next_cursor = _paginate(
            all_items, key_fn=lambda it: it.number, cursor=cursor, limit=limit
        )
        base = f"{_API_PREFIX}/repos/{ref.key}/items"
        return ItemsResponse(
            as_of=_as_of(clock),
            links=_page_links(base, cursor=cursor, next_cursor=next_cursor, limit=limit),
            items=page,
            cursor=next_cursor,
            limit=limit,
        )

    @router.get("/claims", response_model=ClaimsResponse)
    def get_claims(
        reader: Annotated[RoadmapReader, Depends(_request_reader)],
        cursor: Annotated[str | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=_MAX_LIMIT)] = _DEFAULT_LIMIT,
    ) -> ClaimsResponse:
        all_claims = _read_or_503(lambda: resolve(reader).list_claims())
        page, next_cursor = _paginate(
            all_claims, key_fn=lambda c: [c.repo, c.number], cursor=cursor, limit=limit
        )
        return ClaimsResponse(
            as_of=_as_of(clock),
            links=_page_links(
                f"{_API_PREFIX}/claims", cursor=cursor, next_cursor=next_cursor, limit=limit
            ),
            claims=page,
            cursor=next_cursor,
            limit=limit,
        )


def _register_object_routes(
    router: APIRouter,
    *,
    resolve: Callable[[RoadmapReader], RoadmapReader],
    clock: Callable[[], datetime],
) -> None:
    @router.get("/health", response_model=HealthResponse)
    def get_health(
        reader: Annotated[RoadmapReader, Depends(_request_reader)],
    ) -> HealthResponse:
        try:
            snapshot = resolve(reader).read_health()
        except ValkeyReadError, ConnectionError, OSError:
            snapshot = HealthSnapshot(status="down", sentinel=False)
        return HealthResponse(
            as_of=_as_of(clock),
            links={"self": f"{_API_PREFIX}/health", "openapi": f"{_API_PREFIX}/openapi.json"},
            health=snapshot,
        )

    @router.get("/repos/{owner}/{name}/items/{number}", response_model=ItemResponse)
    def get_repo_item(
        owner: str,
        name: str,
        number: int,
        reader: Annotated[RoadmapReader, Depends(_request_reader)],
    ) -> ItemResponse:
        ref = _parse_repo_ref(owner, name)
        item = _read_or_503(lambda: resolve(reader).get_item(ref.key, number))
        if item is None:
            raise HTTPException(status_code=404, detail=f"Item {ref.key}#{number} not found")
        return ItemResponse(
            as_of=_as_of(clock),
            links={
                "self": f"{_API_PREFIX}/repos/{ref.key}/items/{number}",
                "items": f"{_API_PREFIX}/repos/{ref.key}/items",
            },
            item=item,
        )

    @router.get("/budgets", response_model=BudgetsResponse)
    def get_budgets(
        reader: Annotated[RoadmapReader, Depends(_request_reader)],
    ) -> BudgetsResponse:
        budgets = _read_or_503(lambda: resolve(reader).list_budgets())
        return BudgetsResponse(
            as_of=_as_of(clock),
            links={"self": f"{_API_PREFIX}/budgets", "health": f"{_API_PREFIX}/health"},
            budgets=budgets,
        )


def create_roadmap_api_router(
    *,
    get_reader: Callable[[], RoadmapReader] | None = None,
    get_tokens: Callable[[], Mapping[str, str]],
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> APIRouter:
    """Construct the read-only `/api/v1/roadmap` FastAPI router."""

    def require_token(request: Request) -> str:
        presented = _extract_bearer(request)
        token_name = _verify_bearer_token(presented, get_tokens())
        span = trace.get_current_span()
        if span is not None:
            span.set_attribute("token.name", token_name)
        logger.info("roadmap_api_request path=%s token=%s", request.url.path, token_name)
        return token_name

    def resolve(reader: RoadmapReader) -> RoadmapReader:
        return get_reader() if get_reader is not None else reader

    router = APIRouter(
        prefix=_API_PREFIX,
        tags=["roadmap"],
        dependencies=[Depends(require_token)],
    )
    _register_object_routes(router, resolve=resolve, clock=clock)
    _register_collection_routes(router, resolve=resolve, clock=clock)
    return router


__all__ = [
    "BudgetsResponse",
    "ClaimsResponse",
    "HealthResponse",
    "ItemResponse",
    "ItemsResponse",
    "ReposResponse",
    "create_roadmap_api_router",
]
