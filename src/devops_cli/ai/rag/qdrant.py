"""High-reliability client for Qdrant Vector Database using official qdrant-client SDK."""

from __future__ import annotations

import logging
import math
import threading
import urllib.parse
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from http import HTTPStatus
from typing import Any, Final, Protocol, runtime_checkable

import httpx2
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception,
    stop_after_attempt,
    wait_incrementing,
)

from devops_cli.ai.rag.embeddings import EmbeddingsError
from devops_cli.ai.rag.identifiers import find_code_identifier
from devops_cli.config.constants import (
    CONST_RAG_IDENTIFIER_RRF_WEIGHT,
    CONST_RAG_MIN_QDRANT_VERSION,
    CONST_RAG_PREFETCH_LIMIT,
    CONST_RAG_RRF_K,
    CONST_RAG_TEXT_INDEX_FIELD,
)
from devops_cli.config.defaults import (
    DEFAULT_EMBEDDING_BATCH_SIZE,
    DEFAULT_MAX_RETRIES,
    DEFAULT_QDRANT_DISTANCE,
    DEFAULT_QDRANT_QUANTIZATION_ENABLED,
    DEFAULT_QDRANT_URL,
)
from devops_cli.core import clock as clock_seam
from devops_cli.core.validation import _validate_dns_name_syntax
from devops_cli.exceptions import DevOpsCLIError, InvalidURLError, ValidationError
from devops_cli.http.egress import EgressLevel, vet_addresses
from devops_cli.lang import ERRORS
from devops_cli.telemetry import trace_span
from devops_cli.telemetry.instruments import QDRANT_RETRIES_TOTAL, emit

logger = logging.getLogger(__name__)


class _LazyQModels:
    """Lazy accessor for qdrant_client.http.models."""

    def __getattr__(self, name: str) -> Any:
        from qdrant_client.http import models as _qm

        globals()["qmodels"] = _qm
        return getattr(_qm, name)


class _LazyNativeQdrantClient:
    """Lazy callable for qdrant_client.QdrantClient."""

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        from qdrant_client import QdrantClient as _Native

        globals()["NativeQdrantClient"] = _Native
        return _Native(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        from qdrant_client import QdrantClient as _Native

        globals()["NativeQdrantClient"] = _Native
        return getattr(_Native, name)


qmodels: Any = _LazyQModels()
NativeQdrantClient: Any = _LazyNativeQdrantClient()


class QdrantClientError(DevOpsCLIError, RuntimeError):
    """Raised when an interaction with Qdrant fails."""


class QdrantCollectionNotFoundError(QdrantClientError):
    """Raised when a search names a collection that Qdrant does not hold (HTTP 404).

    An index that was never built is a different outcome from a search with no hit, so a caller
    can tell the two apart.
    """

    def __init__(self, name: str) -> None:
        super().__init__(ERRORS.rag.collection_not_found.format(collection=name))
        self.collection = name


class QdrantServerTooOldError(QdrantClientError):
    """Raised when the live Qdrant server version is below the minimum for a new collection or the `code` text index (#9901)."""

    def __init__(self, version: str, *, required: str = CONST_RAG_MIN_QDRANT_VERSION) -> None:
        super().__init__(ERRORS.rag.server_too_old.format(version=version, required=required))
        self.version = version
        self.required = required


def _is_not_found(exc: BaseException) -> bool:
    """Whether Qdrant answered HTTP 404. The status decides, not the words of the answer (#6757)."""
    from qdrant_client.http.exceptions import UnexpectedResponse

    return isinstance(exc, UnexpectedResponse) and exc.status_code == HTTPStatus.NOT_FOUND


# A server that limits the rate, a proxy in front of Qdrant whose backend does not answer, an
# internal error (500, #10580), or a read that timed out on a shard, which Qdrant answers with 408
# from 1.21 and with 500 before (#11073). A retry can succeed. Each other error status, such as
# 400, 401, 403 or 404, is permanent.
_RETRY_STATUSES: Final[frozenset[HTTPStatus]] = frozenset(
    {
        HTTPStatus.REQUEST_TIMEOUT,
        HTTPStatus.TOO_MANY_REQUESTS,
        HTTPStatus.INTERNAL_SERVER_ERROR,
        HTTPStatus.BAD_GATEWAY,
        HTTPStatus.SERVICE_UNAVAILABLE,
        HTTPStatus.GATEWAY_TIMEOUT,
    }
)


def _is_transient_qdrant_error(exc: BaseException) -> bool:
    """Check if an exception is a transient connection, timeout, server disconnect or gateway error.

    For an answer with an error status (`UnexpectedResponse`) the status alone decides (#6757):
    the words of the answer, such as "Timeout" in the body of a 400, do not. A 429 with a
    Retry-After header (`ResourceExhaustedResponse`) is transient and obeys Retry-After.
    """
    try:
        from qdrant_client.common.client_exceptions import ResourceExhaustedResponse
        from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

        if isinstance(exc, (ResourceExhaustedResponse, ResponseHandlingException)):
            return True
        if isinstance(exc, UnexpectedResponse):
            return exc.status_code in _RETRY_STATUSES
    except ImportError:
        pass
    err_str = str(exc).lower()
    return any(
        kw in err_str
        for kw in (
            "server disconnected",
            "connection reset",
            "connection refused",
            "remote protocol error",
            "transport error",
            "broken pipe",
            "timed out",
            "timeout",
        )
    )


def is_transient_qdrant_failure(exc: BaseException) -> bool:
    """Whether `exc` is a `QdrantClientError` that a transient cause broke, after the retries.

    The client wraps the last error of an operation as the cause of the `QdrantClientError` that it
    raises. The cause decides, with the rule that the retries use (`_is_transient_qdrant_error`).
    A later run can get past such a failure. An error with no cause, or with a refusal as cause,
    is no transient failure.
    """
    cause = exc.__cause__
    return (
        isinstance(exc, QdrantClientError)
        and cause is not None
        and _is_transient_qdrant_error(cause)
    )


def _coerce_point_id(p_id: Any) -> int | str:
    """Coerce arbitrary point ID to valid Qdrant integer or UUID string."""
    if isinstance(p_id, int):
        return p_id
    if isinstance(p_id, str):
        try:
            uuid.UUID(p_id)
            return p_id
        except ValueError:
            return str(uuid.uuid5(uuid.NAMESPACE_DNS, p_id))
    return str(uuid.uuid4())


def _build_point_struct(p: dict[str, Any]) -> qmodels.PointStruct:
    """Convert point dictionary to Qdrant PointStruct with a named dense vector."""
    raw_vec = p["vector"]
    vector: dict[str, Any] = dict(raw_vec) if isinstance(raw_vec, dict) else {"dense": raw_vec}
    return qmodels.PointStruct(
        id=_coerce_point_id(p.get("id")),
        vector=vector,
        payload=p.get("payload", {}),
    )


def _parse_must_not_conditions(v: Any) -> list[Any]:
    """Parse a `must_not` mapping of payload fields to values into Qdrant field conditions.

    Raises:
        ValidationError: The value is no mapping. A value that is dropped would leave the points
            that it excludes in the result.
    """
    if not isinstance(v, Mapping):
        raise ValidationError(ERRORS.rag.filter_must_not_shape, field="must_not")
    return [qmodels.FieldCondition(key=k, match=qmodels.MatchValue(value=x)) for k, x in v.items()]


# The bounds that a `must_range` field condition reads, in the order of `qmodels.DatetimeRange`.
_MUST_RANGE_BOUNDS: tuple[str, ...] = ("gt", "gte", "lt", "lte")


def _parse_must_range_conditions(v: Any) -> list[Any]:
    """Parse a `must_range` mapping of payload fields to date bounds into Qdrant range conditions.

    Each field maps to a mapping of one or more of `gt`, `gte`, `lt` and `lte`.

    Raises:
        ValidationError: The value is no mapping, a field holds no mapping, or a field holds no
            bound. A condition that is dropped would leave the points that it excludes, such as
            the expired ones, in the result.
    """
    if not isinstance(v, Mapping):
        raise ValidationError(
            ERRORS.rag.filter_must_range_shape.format(field="must_range"), field="must_range"
        )
    conditions: list[Any] = []
    for key, bounds in v.items():
        present = (
            {name: bounds[name] for name in _MUST_RANGE_BOUNDS if name in bounds}
            if isinstance(bounds, Mapping)
            else {}
        )
        if not present:
            raise ValidationError(ERRORS.rag.filter_must_range_shape.format(field=key), field=key)
        conditions.append(qmodels.FieldCondition(key=key, range=qmodels.DatetimeRange(**present)))
    return conditions


def _parse_any_of_condition(alternatives: Any) -> qmodels.Filter:
    """Parse the `any_of` alternatives into one condition that holds when any of them holds.

    Each alternative is a mapping of payload fields to values that all must match. The `should`
    group is returned as a filter of its own, so the caller nests it inside `must`. A `should` that
    sits beside other `must` conditions, or on the root of a fusion query, is OR-merged with the
    `should` of a prefetch (qdrant/qdrant#10594) and can widen the result.

    Raises:
        ValidationError: There is no alternative, or an alternative names no field. Qdrant reads
            an empty `should` as no condition, so each point would match.
    """
    if (
        not isinstance(alternatives, (list, tuple))
        or not alternatives
        or not all(isinstance(alternative, Mapping) and alternative for alternative in alternatives)
    ):
        raise ValidationError(ERRORS.rag.filter_any_of_empty, field="any_of")
    should: list[Any] = []
    for alternative in alternatives:
        fields = [
            qmodels.FieldCondition(key=k, match=qmodels.MatchValue(value=v))
            for k, v in alternative.items()
        ]
        should.append(fields[0] if len(fields) == 1 else qmodels.Filter(must=fields))
    return qmodels.Filter(should=should)


def _parse_match_any_conditions(v: Any) -> list[Any]:
    """Parse a `match_any` mapping of a payload field to its allowed values.

    Raises:
        ValidationError: The value is no mapping, a field holds no list of values (a string would
            split into characters), or a field has no allowed value, which no point can match.
    """
    if not isinstance(v, Mapping):
        raise ValidationError(
            ERRORS.rag.filter_match_any_shape.format(field="match_any"), field="match_any"
        )
    conditions: list[Any] = []
    for key, values in v.items():
        if not isinstance(values, (list, tuple)):
            raise ValidationError(ERRORS.rag.filter_match_any_shape.format(field=key), field=key)
        if not values:
            raise ValidationError(ERRORS.rag.filter_match_any_empty.format(field=key), field=key)
        conditions.append(qmodels.FieldCondition(key=key, match=qmodels.MatchAny(any=list(values))))
    return conditions


def build_payload_filter(filter_payload: dict[str, Any] | None) -> qmodels.Filter | None:
    """Construct Qdrant Filter from payload match criteria.

    A key of the mapping is a payload field that must equal its value, or one of the keywords:
    `must_not` (fields that must not equal their values), `must_range` (date bounds of fields),
    `any_of` (a list of equality mappings, one of which must match) and `match_any` (fields that
    must equal one of a list of values). Every condition joins the others by AND.
    """
    if not filter_payload:
        return None
    must_conditions: list[Any] = []
    must_not_conditions: list[Any] = []
    for k, v in filter_payload.items():
        match k:
            case "must_not":
                must_not_conditions.extend(_parse_must_not_conditions(v))
            case "must_range":
                must_conditions.extend(_parse_must_range_conditions(v))
            case "any_of":
                must_conditions.append(_parse_any_of_condition(v))
            case "match_any":
                must_conditions.extend(_parse_match_any_conditions(v))
            case _:
                must_conditions.append(
                    qmodels.FieldCondition(key=k, match=qmodels.MatchValue(value=v))
                )
    return qmodels.Filter(
        must=must_conditions if must_conditions else None,
        must_not=must_not_conditions if must_not_conditions else None,
    )


def _format_query_hits(points: list[Any]) -> list[dict[str, Any]]:
    """Format Qdrant search point results into dictionaries."""
    return [{"id": hit.id, "score": hit.score, "payload": hit.payload or {}} for hit in points]


_DEFAULT_RETRY_WAIT = wait_incrementing(start=0.5, increment=0.5)


def _qdrant_wait(state: RetryCallState) -> float:
    """Wait `retry_after_s` for HTTP 429 `ResourceExhaustedResponse`, else 0.5 * attempt."""
    exc = state.outcome.exception() if state.outcome is not None else None
    if exc is not None:
        from qdrant_client.common.client_exceptions import ResourceExhaustedResponse

        if isinstance(exc, ResourceExhaustedResponse):
            return float(max(0, exc.retry_after_s))
    return float(_DEFAULT_RETRY_WAIT(state))


def _record_retry(
    operation: str,
    target: str,
    state: RetryCallState,
) -> None:
    """Log and count a transient Qdrant error before tenacity sleeps for the next attempt.

    The retry counts by operation and error type, not by target, so no collection or file
    name becomes a metric label (#975). qdrant_client raises every transport error as a
    `ResponseHandlingException`, so the type is the error it wraps: a dropped keep-alive
    connection (`RemoteProtocolError`), retried at once, and a read that waited out the
    timeout (`ReadTimeout`) would otherwise share one label. An answer with a status of
    `_RETRY_STATUSES` is not wrapped, so it counts as `UnexpectedResponse` or
    `ResourceExhaustedResponse`.
    """
    if state.outcome is None or (exc := state.outcome.exception()) is None:
        return
    logger.info(
        "Transient error in Qdrant %s(%s) (attempt %d/%d): %s. Reconnecting...",
        operation,
        target,
        state.attempt_number,
        DEFAULT_MAX_RETRIES,
        _error_text(exc),
    )
    try:
        from qdrant_client.http.exceptions import ResponseHandlingException

        is_rhe = isinstance(exc, ResponseHandlingException)
    except ImportError:
        is_rhe = False
    cause = getattr(exc, "source", exc) if is_rhe else exc
    emit(QDRANT_RETRIES_TOTAL, 1, {"operation": operation, "error_type": type(cause).__name__})


def _build_quantization_config(enabled: bool) -> Any:
    """Build the 8-bit TurboQuant config of a new collection, or None to store raw vectors only.

    The quantized copy of each vector is pinned in RAM. A search scores that copy: Qdrant rescores
    against the full vectors by default only for the methods of 2 bits or less.
    """
    if not enabled:
        return None
    return qmodels.TurboQuantization(
        turbo=qmodels.TurboQuantQuantizationConfig(
            bits=qmodels.TurboQuantBitSize.BITS8,
            memory=qmodels.Memory.PINNED,
        )
    )


def qdrant_server_label(url: str) -> str:
    """The `host[:port]` text that a log line, an error or a cache key shows for a Qdrant server.

    The configured URL can hold userinfo, which the client sends as Basic authentication, and a
    path, so no text shows the URL. An `http` or `https` URL shows as `server_label` shows it. A
    `k8s://` address names a Service, so it shows the in-cluster DNS name `<service>.<namespace>`,
    and `:<port>` when the port is a number. A URL that has no origin, and a `k8s://` address that
    names no Service, show as `unknown`, never as their own text.
    """
    from devops_cli.ai.benchmark.labels import server_label
    from devops_cli.config.constants import CONST_AI_BACKEND_HOST_UNKNOWN
    from devops_cli.k8s.service_proxy import ServiceAddressError, is_service_url, parse_service_url

    if not is_service_url(url):
        return server_label(url)
    try:
        service = parse_service_url(url)
    except ServiceAddressError:
        return CONST_AI_BACKEND_HOST_UNKNOWN
    label = f"{service.service}.{service.namespace}"
    return f"{label}:{service.port}" if service.port.isdecimal() else label


def _error_text(exc: BaseException) -> str:
    """The text of an error, with each URL replaced by the label of its server.

    A native or httpx error can hold the request URL, with its userinfo and path, in its text.
    An error message and a log line name the server by label only (#2736).
    """
    from devops_cli.config.constants import CONST_URL_CANDIDATE_RE

    return CONST_URL_CANDIDATE_RE.sub(lambda match: qdrant_server_label(match.group(0)), str(exc))


def _is_missing_collection(exc: BaseException) -> bool:
    """Whether a failed read says that the collection does not exist.

    A server answer says it with HTTP 404, so the status decides (#6757). The local mode of the
    client has no HTTP status: it raises a `ValueError` with the words "not found". Only that
    class reads by its words. The words of each other error never decide. The scroll reads
    (`_scroll_error`), `count_points`, `get_collection_info` and `delete_collection` decide with
    this helper.
    """
    if _is_not_found(exc):
        return True
    return type(exc) is ValueError and "not found" in str(exc).lower()


def _scroll_error(name: str, exc: Exception) -> QdrantClientError | None:
    """The error that a failed scroll of collection `name` raises, or None when the collection
    does not exist, which holds no point."""
    if _is_missing_collection(exc):
        return None
    logger.debug("Error scrolling points in collection %s: %s", name, _error_text(exc))
    return QdrantClientError(f"Scroll failed in '{name}': {_error_text(exc)}")


def _validate_qdrant_url(url: str, *, allow_private: bool) -> None:
    """Validate Qdrant URL before initializing the native client.

    Time-of-check gap: qdrant-client dials through httpx and grpcio. vet_addresses
    verifies the host at check time; a later lookup by qdrant-client could yield
    a different address.
    """
    clean_url = str(url).strip()
    try:
        parsed = httpx2.URL(clean_url)
    except Exception as exc:
        raise InvalidURLError(clean_url, reason=f"Invalid Qdrant URL: {_error_text(exc)}") from exc

    if parsed.scheme not in ("http", "https"):
        raise InvalidURLError(
            clean_url,
            reason=f"Invalid Qdrant URL scheme '{parsed.scheme}': must be http or https",
        )
    if not parsed.host:
        raise InvalidURLError(clean_url, reason="Qdrant URL missing valid hostname")

    _validate_dns_name_syntax(parsed.host, clean_url, "Qdrant", InvalidURLError)

    port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 6333)
    level = EgressLevel.PRIVATE if allow_private else EgressLevel.LOOPBACK
    vet_addresses(parsed.host, port, level)


@runtime_checkable
class QdrantProtocol(Protocol):
    """Protocol for Qdrant vector store operations."""

    def is_alive(self, *, force_check: bool = False) -> bool: ...

    def get_server_version(self) -> str: ...

    def ensure_collection(
        self,
        name: str,
        vector_size: int,
        distance: str = ...,
        enable_quantization: bool | None = None,
        *,
        text_index: bool = False,
    ) -> bool: ...

    def upsert_points(
        self,
        name: str,
        points: list[dict[str, Any]],
        batch_size: int = ...,
        *,
        ensure: bool = True,
    ) -> int: ...

    def search_points(
        self,
        name: str,
        query_vector: list[float],
        *,
        limit: int = 10,
        score_threshold: float | None = None,
        filter_payload: dict[str, Any] | None = None,
        query_text: str | None = None,
        prefetch_limit: int = CONST_RAG_PREFETCH_LIMIT,
        rrf_k: int = CONST_RAG_RRF_K,
        with_payload: bool | Sequence[str] = True,
    ) -> list[dict[str, Any]]: ...

    def get_collection_info(self, name: str) -> dict[str, Any]: ...

    def update_collection_metadata(self, name: str, metadata: dict[str, Any]) -> None: ...

    def count_points(self, name: str, filter_payload: dict[str, Any] | None = None) -> int: ...

    def facet(
        self,
        name: str,
        key: str,
        *,
        filter_payload: dict[str, Any] | None = None,
        limit: int = 1000,
    ) -> dict[str, int]: ...

    def scroll_points(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        limit: int = 1,
        with_payload: bool = True,
        with_vectors: bool = False,
        order_by: str | None = None,
        descending: bool = False,
    ) -> list[dict[str, Any]]: ...

    def scroll_payloads(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        keys: Sequence[str],
        page_size: int,
    ) -> Iterator[dict[str, Any]]: ...

    def scroll_vectors(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        key: str,
        page_size: int,
    ) -> Iterator[tuple[Any, list[float]]]: ...

    def delete_points_by_files(
        self,
        name: str,
        file_paths: list[str],
        project_name: str | None = None,
        batch_size: int = 500,
        *,
        keep_ids: Sequence[str] = (),
    ) -> bool: ...

    def delete_points_by_project(
        self,
        name: str,
        project_name: str,
        batch_size: int = 500,
    ) -> bool: ...

    def delete_points_by_expiry(
        self,
        name: str,
        before: str,
    ) -> bool: ...

    def set_payload(
        self,
        name: str,
        payload: dict[str, Any],
        filter_payload: dict[str, Any] | None = None,
        *,
        wait: bool = True,
    ) -> None: ...


def create_native_qdrant_client(
    base_url: str,
    *,
    api_key: str | None = None,
    timeout: float = 30.0,
) -> NativeQdrantClient:
    """Construct the native Qdrant client for the configured address.

    A `k8s://` address is reached through the Kubernetes API server rather than a
    localhost port-forward, which is what lets the same configuration work on any
    cluster with no background tunnel to keep alive. The client accepts a base URL and
    a path prefix separately, which is exactly the shape of a proxy endpoint, so the
    credentials and TLS material from the kubeconfig can be handed to a library this
    project does not control.
    """
    from devops_cli.k8s.service_proxy import is_service_url

    if not is_service_url(base_url):
        port = urllib.parse.urlparse(base_url).port
        return NativeQdrantClient(
            url=base_url,
            port=port,
            api_key=api_key,
            timeout=math.ceil(timeout),
            check_compatibility=False,
        )

    from devops_cli.k8s.service_proxy import parse_service_url, resolve_proxy_connection

    connection = resolve_proxy_connection(parse_service_url(base_url))
    port = urllib.parse.urlparse(connection.base_url).port
    return NativeQdrantClient(
        url=connection.base_url,
        port=port,
        prefix=connection.prefix,
        headers=connection.headers,
        verify=connection.ssl_context,
        api_key=api_key,
        timeout=math.ceil(timeout),
        check_compatibility=False,
    )


_QDRANT_CLIENT_OVERRIDE: QdrantProtocol | None = None


def install_qdrant_client(override: QdrantProtocol | None) -> None:
    """Install or remove a Qdrant client override for tests."""
    global _QDRANT_CLIENT_OVERRIDE
    _QDRANT_CLIENT_OVERRIDE = override


def reset_qdrant_client() -> None:
    """Reset the Qdrant client override."""
    global _QDRANT_CLIENT_OVERRIDE
    _QDRANT_CLIENT_OVERRIDE = None


def get_qdrant_client_override() -> QdrantProtocol | None:
    """Return the active Qdrant client override, if any."""
    return _QDRANT_CLIENT_OVERRIDE


class QdrantClient:
    """Client for Qdrant vector database using official Qdrant Python SDK."""

    def __init__(
        self,
        base_url: str = DEFAULT_QDRANT_URL,
        *,
        client: NativeQdrantClient | None = None,
        api_key: str | None = None,
        allow_private_network: bool = True,
        timeout: float | None = None,
    ) -> None:
        parsed = urllib.parse.urlparse(base_url)
        if not parsed.scheme or not parsed.netloc:
            raise InvalidURLError(base_url, reason="missing scheme or host in qdrant.url")
        self.base_url = urllib.parse.urlunparse(parsed).rstrip("/")
        self.api_key: str | None = api_key
        if self.api_key is None:
            try:
                from devops_cli.config.settings import get_qdrant_api_key, load_settings

                self.api_key = get_qdrant_api_key(load_settings())
            except Exception as err:  # noqa: BLE001
                logger.debug(
                    "Failed to resolve Qdrant API key from settings: %s", type(err).__name__
                )
                self.api_key = None
        self.allow_private_network = allow_private_network
        # `qdrant.timeout`, which searches and indexing writes both wait, from the loaded settings
        # when the caller gives none (#2447). The native client takes whole seconds, so it is sent
        # rounded up, never down to 0.
        if timeout is None:
            from devops_cli.config.settings import load_settings

            timeout = load_settings().qdrant.timeout
        self.timeout = timeout

        # Validate URL for SSRF protection. A k8s:// address names a Service rather than a
        # host, so there is no host here to validate; what is actually dialled is the API
        # server from the kubeconfig, which is trusted by definition -- if it were not, the
        # credentials in that file would already be the larger problem.
        from devops_cli.k8s.service_proxy import is_service_url

        if not is_service_url(self.base_url):
            _validate_qdrant_url(self.base_url, allow_private=self.allow_private_network)

        self._client: NativeQdrantClient | None = client
        self._injected_client: bool = client is not None
        # Retrieval searches its collections at once, so they would otherwise each build one.
        self._client_lock = threading.Lock()
        self._last_alive: tuple[float, bool] | None = None
        self._verified_collections: dict[str, int] = {}
        self._verified_text_index: set[str] = set()
        self._dim_mismatch_warned: set[str] = set()

    @property
    def server_label(self) -> str:
        """The `host[:port]` text that names this client's server in a log line or a cache key."""
        return qdrant_server_label(self.base_url)

    def _server_span_attributes(self) -> dict[str, Any]:
        """`server.address` and `server.port` of the Qdrant server that a span names.

        The configured URL can hold userinfo, which the client sends as Basic authentication, and a
        path. A span names the server by host and port only. An `http` or `https` URL gives the
        host and port of its httpx2 origin. A `k8s://` address names a Service, so its span names
        the in-cluster DNS name `<service>.<namespace>`, and the port when it is a number. The
        httpx2 origin of that address is the namespace, with no port.
        """
        from devops_cli.ai.client.models import origin_span_attributes
        from devops_cli.config.constants import CONST_AI_BACKEND_HOST_UNKNOWN
        from devops_cli.http.urls import get_url_origin
        from devops_cli.k8s.service_proxy import (
            ServiceAddressError,
            is_service_url,
            parse_service_url,
        )

        if not is_service_url(self.base_url):
            return origin_span_attributes(get_url_origin(self.base_url))
        try:
            service = parse_service_url(self.base_url)
        except ServiceAddressError:
            return {"server.address": CONST_AI_BACKEND_HOST_UNKNOWN}
        attributes: dict[str, Any] = {"server.address": f"{service.service}.{service.namespace}"}
        if service.port.isdecimal():
            attributes["server.port"] = int(service.port)
        return attributes

    def _get_client(self, force_refresh: bool = False) -> NativeQdrantClient:
        with self._client_lock:
            if self._injected_client and self._client is not None:
                return self._client
            if self._client is None or force_refresh:
                self._client = create_native_qdrant_client(
                    self.base_url,
                    api_key=self.api_key,
                    timeout=self.timeout,
                )
            return self._client

    def _execute_with_retry(
        self,
        fn: Callable[[NativeQdrantClient], Any],
        operation: str,
        target: str = "",
    ) -> Any:
        """Execute a Qdrant client operation with automatic reconnect via tenacity.Retrying.

        `operation` names the client method for the retry counter, and `target` what it acts
        on, for the log only.
        """
        retrying = Retrying(
            stop=stop_after_attempt(DEFAULT_MAX_RETRIES),
            wait=_qdrant_wait,
            retry=retry_if_exception(_is_transient_qdrant_error),
            before_sleep=lambda state: _record_retry(operation, target, state),
            sleep=clock_seam.sleep,
            reraise=True,
        )
        attempt_no = 0

        def _call() -> Any:
            nonlocal attempt_no
            attempt_no += 1
            return fn(self._get_client(force_refresh=(attempt_no > 1)))

        return retrying(_call)

    def is_alive(self, *, force_check: bool = False) -> bool:
        """Check if Qdrant server is reachable and responsive (cached for 15s)."""
        now = clock_seam.monotonic()
        if not force_check and self._last_alive is not None:
            last_time, status = self._last_alive
            if now - last_time < 15.0:
                return status

        try:
            # Built through the same path as every other request. Constructing a client
            # directly from base_url here bypassed the handling for cluster-service
            # addresses, so a store that could list its collections still reported itself
            # as unreachable.
            client = self._get_client()
            client.get_collections()
            self._last_alive = (now, True)
            return True
        except Exception:  # noqa: BLE001
            self._last_alive = (now, False)
            return False

    def list_collections(self) -> list[str]:
        """List all collection names in the Qdrant instance."""
        try:
            res = self._execute_with_retry(lambda c: c.get_collections(), "list_collections")
            return [c.name for c in res.collections]
        except Exception as exc:
            logger.debug(
                "Failed to list Qdrant collections from %s: %s", self.server_label, _error_text(exc)
            )
            raise QdrantClientError(f"Error connecting to Qdrant: {_error_text(exc)}") from exc

    def get_collection_info(self, name: str) -> dict[str, Any]:
        """Fetch metadata, vectors count, and status for a collection."""
        try:
            info = self._execute_with_retry(
                lambda c: c.get_collection(collection_name=name), "get_collection_info", name
            )
            points_count = info.points_count or 0
            vectors_count = getattr(info, "indexed_vectors_count", None) or points_count
            status_val = (
                str(info.status.value) if hasattr(info.status, "value") else str(info.status)
            )
            params = getattr(info.config, "params", None)
            vectors_cfg = getattr(params, "vectors", None)
            vector_size = (
                getattr(vectors_cfg.get("dense"), "size", None)
                if isinstance(vectors_cfg, dict)
                else getattr(vectors_cfg, "size", None)
            )
            return {
                "status": status_val,
                "points_count": points_count,
                "vectors_count": vectors_count,
                "vector_size": vector_size,
                "payload_schema": getattr(info, "payload_schema", {}) or {},
                "metadata": getattr(info.config, "metadata", None) or {},
            }
        except Exception as exc:
            if _is_missing_collection(exc):
                return {}
            logger.debug("Failed to get Qdrant collection %s info: %s", name, _error_text(exc))
            raise QdrantClientError(f"Error fetching collection info: {_error_text(exc)}") from exc

    def update_collection_metadata(self, name: str, metadata: dict[str, Any]) -> None:
        """Merge `metadata` into the metadata of a collection, by top-level key.

        Qdrant replaces the value of each given key whole, removes the key of a None value, and
        keeps each other key. The write touches no point.

        Raises:
            QdrantCollectionNotFoundError: Qdrant answered HTTP 404 for the collection.
            QdrantClientError: Each other failure.
        """
        try:
            self._execute_with_retry(
                lambda c: c.update_collection(collection_name=name, metadata=metadata),
                "update_collection_metadata",
                name,
            )
        except Exception as exc:
            if _is_not_found(exc):
                raise QdrantCollectionNotFoundError(name) from exc
            raise QdrantClientError(
                f"Metadata update failed in '{name}': {_error_text(exc)}"
            ) from exc

    def _is_local_client(self) -> bool:
        """Whether the wrapped SDK client runs against in-memory `QdrantLocal`."""
        inner = getattr(self._get_client(), "_client", None)
        if inner is None:
            return False
        from qdrant_client.local.qdrant_local import QdrantLocal

        return isinstance(inner, QdrantLocal)

    def get_server_version(self) -> str:
        """Return the live Qdrant server version string from `GET /` (#9901)."""
        try:
            info = self._execute_with_retry(lambda c: c.info(), "get_server_version")
            return str(getattr(info, "version", "") or "")
        except Exception as exc:
            raise QdrantClientError(
                f"Error fetching Qdrant server version: {_error_text(exc)}"
            ) from exc

    def _require_minimum_server_version(self) -> None:
        """Refuse a new collection or `content` index when the live server is below 1.20.0 (#9901)."""
        if self._is_local_client():
            return
        from packaging.version import InvalidVersion, Version

        version_text = self.get_server_version()
        try:
            parsed = Version(version_text)
        except InvalidVersion as exc:
            raise QdrantServerTooOldError(version_text) from exc
        if parsed < Version(CONST_RAG_MIN_QDRANT_VERSION):
            raise QdrantServerTooOldError(version_text)

    def ensure_collection(
        self,
        name: str,
        vector_size: int,
        distance: str = DEFAULT_QDRANT_DISTANCE,
        quantize: bool = DEFAULT_QDRANT_QUANTIZATION_ENABLED,
        *,
        text_index: bool = False,
    ) -> bool:
        """Create a collection if absent, and raise `EmbeddingsError` when its dimension differs.

        `quantize` adds an 8-bit TurboQuant copy of each vector of a new collection. The copy
        trades a small amount of recall for a quarter of the RAM that float32 vectors need. An
        existing collection keeps its quantization.
        """
        if self._verified_collections.get(name) == vector_size and (
            not text_index or name in self._verified_text_index
        ):
            return True

        info = self.get_collection_info(name)
        if info:
            curr_size = info.get("vector_size")
            if isinstance(curr_size, int) and curr_size != vector_size:
                raise EmbeddingsError(
                    f"Qdrant collection '{name}' vector dimension mismatch (existing: {curr_size}, required: {vector_size}). "
                    "Fix: run `devops ai rag clear --force`, then `devops ai rag index --force`.",
                    is_transient=False,
                    details={
                        "collection": name,
                        "collection_dimension": curr_size,
                        "required_dimension": vector_size,
                        "fix": "devops ai rag clear --force && devops ai rag index --force",
                    },
                )
            elif isinstance(curr_size, int):
                existing_schema = info.get("payload_schema", {})
                if text_index and CONST_RAG_TEXT_INDEX_FIELD not in existing_schema:
                    self._require_minimum_server_version()
                self._ensure_payload_indexes(name, existing_schema, text_index=text_index)
                self._verified_collections[name] = vector_size
                if text_index:
                    self._verified_text_index.add(name)
                return True

        self._require_minimum_server_version()

        dist_enum = getattr(qmodels.Distance, distance.upper(), qmodels.Distance.COSINE)
        try:
            self._execute_with_retry(
                lambda c: c.create_collection(
                    collection_name=name,
                    vectors_config={
                        "dense": qmodels.VectorParams(size=vector_size, distance=dist_enum),
                    },
                    hnsw_config=qmodels.HnswConfigDiff(m=16, ef_construct=100),
                    quantization_config=_build_quantization_config(quantize),
                ),
                "create_collection",
                name,
            )
            self._ensure_payload_indexes(name, {}, text_index=text_index)
            self._verified_collections[name] = vector_size
            if text_index:
                self._verified_text_index.add(name)
            return True
        except Exception as exc:
            raise QdrantClientError(
                f"Error creating collection '{name}': {_error_text(exc)}"
            ) from exc

    def _ensure_payload_indexes(
        self, name: str, existing_schema: dict[str, Any], *, text_index: bool = False
    ) -> None:
        """Create missing payload indexes on the collection."""
        if self._is_local_client():
            return
        from devops_cli.config.constants import CONST_RAG_PAYLOAD_INDEXES

        for spec in CONST_RAG_PAYLOAD_INDEXES:
            if spec.get("requires_text_index") and not text_index:
                continue
            field_name = spec["field_name"]
            if field_name in existing_schema:
                continue
            is_tenant = spec.get("is_tenant", False)
            raw_schema = spec["field_schema"]
            if is_tenant:
                field_schema = qmodels.KeywordIndexParams(
                    type=qmodels.PayloadSchemaType.KEYWORD,
                    is_tenant=True,
                )
            elif isinstance(raw_schema, Mapping):
                field_schema = qmodels.TextIndexParams(**raw_schema)
            else:
                field_schema = qmodels.PayloadSchemaType(raw_schema)

            def _create_idx(
                client: NativeQdrantClient, fn: str = field_name, fs: Any = field_schema
            ) -> Any:
                return client.create_payload_index(
                    collection_name=name,
                    field_name=fn,
                    field_schema=fs,
                    wait=True,
                )

            try:
                self._execute_with_retry(
                    _create_idx,
                    "create_payload_index",
                    f"{name}:{field_name}",
                )
            except Exception as exc:
                raise QdrantClientError(
                    f"Error creating payload index '{field_name}' on collection '{name}': "
                    f"{_error_text(exc)}"
                ) from exc

    def delete_collection(self, name: str) -> bool:
        """Delete a collection from Qdrant."""
        self._verified_collections.pop(name, None)
        self._verified_text_index.discard(name)
        self._dim_mismatch_warned.discard(name)
        try:
            res = self._execute_with_retry(
                lambda c: c.delete_collection(collection_name=name), "delete_collection", name
            )
            return bool(res)
        except Exception as exc:
            if _is_missing_collection(exc):
                return True
            raise QdrantClientError(
                f"Error deleting collection '{name}': {_error_text(exc)}"
            ) from exc

    def _upsert_batch_with_retry(self, name: str, point_structs: list[qmodels.PointStruct]) -> None:
        """Upsert a single batch of point structs with exponential backoff on transient errors."""
        try:
            self._execute_with_retry(
                lambda c: c.upsert(collection_name=name, points=point_structs, wait=True),
                "upsert_points",
                name,
            )
        except Exception as exc:
            raise QdrantClientError(
                f"Error upserting points into '{name}': {_error_text(exc)}"
            ) from exc

    def upsert_points(
        self,
        name: str,
        points: list[dict[str, Any]],
        *,
        batch_size: int = DEFAULT_EMBEDDING_BATCH_SIZE,
        ensure: bool = True,
    ) -> int:
        """Upsert a list of point dictionaries (id, vector, payload) in batches."""
        if not points:
            return 0

        if ensure:
            first_vec = points[0].get("vector")
            vec_dim = 0
            if isinstance(first_vec, list):
                vec_dim = len(first_vec)
            elif isinstance(first_vec, dict) and isinstance(first_vec.get("dense"), list):
                vec_dim = len(first_vec["dense"])
            if vec_dim > 0:
                self.ensure_collection(name, vector_size=vec_dim)

        with trace_span(
            "qdrant.upsert_points",
            attributes={
                "db.system": "qdrant",
                "db.operation": "upsert_points",
                "db.collection.name": name,
                "collection": name,
                **self._server_span_attributes(),
                "points_count": len(points),
            },
        ):
            total_upserted = 0
            for i in range(0, len(points), batch_size):
                batch = points[i : i + batch_size]
                point_structs = [_build_point_struct(p) for p in batch]
                self._upsert_batch_with_retry(name, point_structs)
                total_upserted += len(batch)

            return total_upserted

    def search_points(
        self,
        name: str,
        query_vector: list[float],
        *,
        limit: int,
        score_threshold: float | None = None,
        filter_payload: dict[str, Any] | None = None,
        query_text: str | None = None,
        prefetch_limit: int = CONST_RAG_PREFETCH_LIMIT,
        rrf_k: int = CONST_RAG_RRF_K,
        with_payload: bool | Sequence[str] = True,
    ) -> list[dict[str, Any]]:
        """Search nearest vector points, using dense + full-text RRF when query_text is set.

        The filter goes inside each prefetch of the fusion query, so each candidate list holds
        only points that match it. `with_payload` is True for the whole payload, or a list of the
        payload keys to return, which cuts the bytes that the answer holds.

        Raises:
            QdrantCollectionNotFoundError: Qdrant answered HTTP 404. A collection with no point
                gives an empty list.
        """
        query_filter = build_payload_filter(filter_payload)
        lexical_query = query_text.strip() if query_text else ""
        payload_selector: Any = (
            with_payload
            if isinstance(with_payload, bool)
            else qmodels.PayloadSelectorInclude(include=list(with_payload))
        )

        def _query_op(c: NativeQdrantClient) -> Any:
            if lexical_query:
                identifier = find_code_identifier(lexical_query)
                prefetches = [
                    qmodels.Prefetch(
                        query=query_vector,
                        using="dense",
                        limit=prefetch_limit,
                        filter=query_filter,
                    ),
                    qmodels.Prefetch(
                        query=qmodels.TextQuery(text=lexical_query),
                        using=CONST_RAG_TEXT_INDEX_FIELD,
                        limit=prefetch_limit,
                        filter=query_filter,
                    ),
                ]
                weights: list[float] = [1.0, 1.0]
                if identifier is not None:
                    prefetches.append(
                        qmodels.Prefetch(
                            query=qmodels.TextQuery(text=identifier),
                            using=CONST_RAG_TEXT_INDEX_FIELD,
                            limit=prefetch_limit,
                            filter=query_filter,
                        )
                    )
                    weights.append(CONST_RAG_IDENTIFIER_RRF_WEIGHT)
                return c.query_points(
                    collection_name=name,
                    prefetch=prefetches,
                    query=qmodels.RrfQuery(rrf=qmodels.Rrf(k=rrf_k, weights=weights)),
                    limit=limit,
                    score_threshold=None,
                    with_payload=payload_selector,
                )
            return c.query_points(
                collection_name=name,
                query=query_vector,
                using="dense",
                limit=limit,
                score_threshold=score_threshold,
                query_filter=query_filter,
                with_payload=payload_selector,
            )

        with trace_span(
            "ai.rag.qdrant_search",
            attributes={
                "db.system": "qdrant",
                "db.operation": "query_points",
                "collection.name": name,
                "limit": limit,
            },
        ) as q_span:
            try:
                res = self._execute_with_retry(_query_op, "search_points", name)
                hits = _format_query_hits(res.points)
                q_span.set_attribute("db.response.returned_points", len(hits))
                if hits:
                    q_span.set_attribute("db.response.top_score", hits[0]["score"])
                return hits
            except Exception as exc:
                if _is_not_found(exc):
                    raise QdrantCollectionNotFoundError(name) from exc
                err_str = str(exc).lower()
                if (
                    "vector dimension error" in err_str
                    or "dimension error" in err_str
                    or "not aligned" in err_str
                ):
                    clean_err = _error_text(exc).split("Raw response content:")[0].strip()[:256]
                    raise EmbeddingsError(
                        f"Qdrant collection '{name}' vector dimension mismatch ({clean_err}). "
                        "Fix: run `devops ai rag clear --force`, then `devops ai rag index --force`.",
                        is_transient=False,
                        details={
                            "collection": name,
                            "query_dimension": len(query_vector),
                            "error": clean_err,
                            "fix": "devops ai rag clear --force && devops ai rag index --force",
                        },
                    ) from exc
                logger.debug("Error searching collection %s: %s", name, _error_text(exc))
                raise QdrantClientError(f"Search failed in '{name}': {_error_text(exc)}") from exc

    def facet(
        self,
        name: str,
        key: str,
        *,
        filter_payload: dict[str, Any] | None = None,
        limit: int = 1000,
    ) -> dict[str, int]:
        """Count the points of each value of the payload `key`, the value with most points first.

        The count covers the points that match `filter_payload`, and each value of an array field
        counts once for each point. Qdrant needs a keyword index on `key`, and gives approximate
        counts. A collection that Qdrant does not hold (HTTP 404) has no value, so it gives `{}`.

        Raises:
            QdrantClientError: Qdrant refused the request, for example for a key with no index.
        """
        query_filter = build_payload_filter(filter_payload)

        def _facet_op(c: NativeQdrantClient) -> Any:
            return c.facet(collection_name=name, key=key, facet_filter=query_filter, limit=limit)

        try:
            res = self._execute_with_retry(_facet_op, "facet", name)
        except Exception as exc:
            if _is_not_found(exc):
                return {}
            logger.debug("Error faceting collection %s by %s: %s", name, key, _error_text(exc))
            raise QdrantClientError(f"Facet failed in '{name}': {_error_text(exc)}") from exc
        return {str(hit.value): hit.count for hit in res.hits}

    def count_points(self, name: str, filter_payload: dict[str, Any] | None = None) -> int:
        """Count points in a collection, optionally matching filter criteria."""
        query_filter = build_payload_filter(filter_payload)

        def _count_op(c: NativeQdrantClient) -> Any:
            return c.count(collection_name=name, count_filter=query_filter, exact=True)

        try:
            res = self._execute_with_retry(_count_op, "count_points", name)
            return int(getattr(res, "count", 0))
        except Exception as exc:
            if _is_missing_collection(exc):
                return 0
            logger.debug("Error counting points in collection %s: %s", name, _error_text(exc))
            raise QdrantClientError(f"Count failed in '{name}': {_error_text(exc)}") from exc

    def scroll_points(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        limit: int = 1,
        with_payload: bool = True,
        with_vectors: bool = False,
        order_by: str | None = None,
        descending: bool = False,
    ) -> list[dict[str, Any]]:
        """Scroll points in a collection with optional filter.

        `order_by` names a payload field that Qdrant orders the points by, the smallest value
        first or, with `descending`, the largest. Qdrant leaves out each point that does not hold
        the field, and refuses the order of a field with no range index, such as a datetime index.
        """
        query_filter = build_payload_filter(filter_payload)
        order = (
            qmodels.OrderBy(
                key=order_by,
                direction=qmodels.Direction.DESC if descending else qmodels.Direction.ASC,
            )
            if order_by
            else None
        )

        def _scroll_op(c: NativeQdrantClient) -> Any:
            return c.scroll(
                collection_name=name,
                scroll_filter=query_filter,
                limit=limit,
                with_payload=with_payload,
                with_vectors=with_vectors,
                order_by=order,
            )

        try:
            res = self._execute_with_retry(_scroll_op, "scroll_points", name)
            records = res[0] if isinstance(res, tuple) else getattr(res, "points", res)
            return [
                {
                    "id": getattr(r, "id", None),
                    "payload": getattr(r, "payload", {}) or {},
                    "vector": getattr(r, "vector", None),
                }
                for r in records
            ]
        except Exception as exc:
            error = _scroll_error(name, exc)
            if error is None:
                return []
            raise error from exc

    def scroll_payloads(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        keys: Sequence[str],
        page_size: int,
    ) -> Iterator[dict[str, Any]]:
        """Yield the payload `keys` of each point of a collection that matches the filter.

        Each request reads one page of at most `page_size` points, with no vector. A collection
        that does not exist holds no point.
        """
        for record in self._scroll_pages(
            "scroll_payloads",
            name,
            filter_payload,
            page_size,
            with_payload=list(keys),
            with_vectors=False,
        ):
            yield getattr(record, "payload", None) or {}

    def scroll_vectors(
        self,
        name: str,
        filter_payload: dict[str, Any] | None = None,
        *,
        key: str,
        page_size: int,
    ) -> Iterator[tuple[Any, list[float]]]:
        """Yield the payload `key` and the dense vector of each point that matches the filter.

        A page holds each vector whole, so `page_size` bounds the memory of the read. A collection
        that does not exist holds no point.
        """
        for record in self._scroll_pages(
            "scroll_vectors",
            name,
            filter_payload,
            page_size,
            with_payload=[key],
            with_vectors=["dense"],
        ):
            yield (record.payload or {}).get(key), record.vector["dense"]

    def _scroll_pages(
        self,
        operation: str,
        name: str,
        filter_payload: dict[str, Any] | None,
        page_size: int,
        *,
        with_payload: list[str],
        with_vectors: bool | list[str],
    ) -> Iterator[Any]:
        """Yield each record of a collection that matches the filter, one request for each page.

        Each request waits at most the timeout of the client. The next request starts at the offset
        that Qdrant returns with the page, so the read ends at the page with no next offset and
        holds one page in memory.
        """
        query_filter = build_payload_filter(filter_payload)
        offset: Any = None
        while True:

            def _page_op(c: NativeQdrantClient, start: Any = offset) -> Any:
                return c.scroll(
                    collection_name=name,
                    scroll_filter=query_filter,
                    limit=page_size,
                    offset=start,
                    with_payload=with_payload,
                    with_vectors=with_vectors,
                )

            try:
                records, offset = self._execute_with_retry(_page_op, operation, name)
            except Exception as exc:
                error = _scroll_error(name, exc)
                if error is None:
                    return
                raise error from exc
            yield from records
            if offset is None:
                return

    def delete_points_by_files(
        self,
        name: str,
        file_paths: Sequence[str],
        *,
        project_name: str | None = None,
        keep_ids: Sequence[str] = (),
        wait: bool = True,
    ) -> bool:
        """Delete the indexed chunks of multiple file paths in batches, optionally scoped to a
        project. The points of `keep_ids` stay."""
        if not file_paths:
            return True
        kept = [_coerce_point_id(point_id) for point_id in keep_ids]
        batch_size = 100
        for i in range(0, len(file_paths), batch_size):
            batch = list(file_paths[i : i + batch_size])
            match_cond = (
                qmodels.MatchValue(value=batch[0])
                if len(batch) == 1
                else qmodels.MatchAny(any=batch)
            )
            must_conditions: list[qmodels.Condition] = [
                qmodels.FieldCondition(key="file_path", match=match_cond)
            ]
            if project_name:
                must_conditions.append(
                    qmodels.FieldCondition(
                        key="project_name",
                        match=qmodels.MatchValue(value=project_name),
                    )
                )
            file_filter = qmodels.Filter(
                must=must_conditions,
                must_not=[qmodels.HasIdCondition(has_id=kept)] if kept else None,
            )

            def _delete_batch(
                client: NativeQdrantClient, current_filter: qmodels.Filter = file_filter
            ) -> Any:
                return client.delete(
                    collection_name=name,
                    points_selector=qmodels.FilterSelector(filter=current_filter),
                    wait=wait,
                )

            try:
                self._execute_with_retry(
                    _delete_batch,
                    "delete_points_by_files",
                    f"{name}, {len(batch)} files, project={project_name}",
                )
            except Exception as exc:
                logger.debug(
                    "Failed to delete points by files in %s (project: %s): %s",
                    name,
                    project_name,
                    _error_text(exc),
                )
                raise QdrantClientError(f"Delete failed in '{name}': {_error_text(exc)}") from exc
        return True

    def delete_points_by_project(
        self,
        name: str,
        project_name: str,
        *,
        wait: bool = True,
    ) -> bool:
        """Delete all indexed chunks for a project."""
        if not project_name:
            return True
        proj_filter = qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="project_name",
                    match=qmodels.MatchValue(value=project_name),
                )
            ]
        )

        def _delete_proj(client: NativeQdrantClient) -> Any:
            return client.delete(
                collection_name=name,
                points_selector=qmodels.FilterSelector(filter=proj_filter),
                wait=wait,
            )

        try:
            self._execute_with_retry(
                _delete_proj,
                "delete_points_by_project",
                f"{name}, project={project_name}",
            )
            return True
        except Exception as exc:
            logger.debug(
                "Failed to delete points by project in %s (project: %s): %s",
                name,
                project_name,
                _error_text(exc),
            )
            raise QdrantClientError(
                f"Delete by project failed in '{name}': {_error_text(exc)}"
            ) from exc

    def delete_points_by_expiry(
        self,
        name: str,
        before: str,
        *,
        wait: bool = True,
    ) -> bool:
        """Delete each point of a collection whose `expiry` payload is earlier than `before`."""
        expiry_filter = qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="expiry",
                    range=qmodels.DatetimeRange(lt=before),
                )
            ]
        )

        def _delete_expired(client: NativeQdrantClient) -> Any:
            return client.delete(
                collection_name=name,
                points_selector=qmodels.FilterSelector(filter=expiry_filter),
                wait=wait,
            )

        try:
            self._execute_with_retry(
                _delete_expired,
                "delete_points_by_expiry",
                f"{name}, before={before}",
            )
            return True
        except Exception as exc:
            logger.debug(
                "Failed to delete expired points in %s (before: %s): %s",
                name,
                before,
                _error_text(exc),
            )
            raise QdrantClientError(
                f"Delete by expiry failed in '{name}': {_error_text(exc)}"
            ) from exc

    def set_payload(
        self,
        name: str,
        payload: dict[str, Any],
        filter_payload: dict[str, Any] | None = None,
        *,
        wait: bool = True,
    ) -> None:
        """Set or update payload fields on the points that match the filter.

        A filter with no condition matches no point, so such a call writes nothing.

        Raises:
            QdrantCollectionNotFoundError: Qdrant answered HTTP 404 for the collection.
            QdrantClientError: Each other failure. The status decides, not the words of the
                answer, and a failed write never reads as a write that is done. A write that
                Qdrant has not finished at its time limit is sent again, and waits behind the
                first one. It raises when the last attempt is not finished either.
        """
        query_filter = build_payload_filter(filter_payload)
        if query_filter is None:
            return

        def _set_op(client: NativeQdrantClient) -> Any:
            result = client.set_payload(
                collection_name=name,
                payload=payload,
                points=query_filter,
                wait=wait,
            )
            # Qdrant answers HTTP 200 for a write that it accepted and has not finished.
            if result.status == qmodels.UpdateStatus.WAIT_TIMEOUT:
                raise TimeoutError("Qdrant timed out before it finished the write")

        try:
            self._execute_with_retry(_set_op, "set_payload", name)
        except Exception as exc:
            if _is_not_found(exc):
                raise QdrantCollectionNotFoundError(name) from exc
            raise QdrantClientError(f"Set payload failed in '{name}': {_error_text(exc)}") from exc
