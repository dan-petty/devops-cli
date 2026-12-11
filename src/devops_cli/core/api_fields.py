"""Frozen API route field table and close-match hint generator for ADR 0037 commands (#7812).

Each covered HTTP API command in `COVERED_API_COMMANDS` maps to the non-session routes of its
dry-run plan, listing query/body fields and path parameters alongside the published API description
URL (or `hand-written` when no published specification exists). `api_field_hint` takes only the
command path and typed option name — never an argument value — and formats one canonical sentence
naming the matched field and route.
"""

from __future__ import annotations

import difflib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

FieldLocation = Literal["query", "body", "path"]
HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]

_ARGOCD_SWAGGER: Final = (
    "https://raw.githubusercontent.com/argoproj/argo-cd/master/assets/swagger.json"
)
_GRAFANA_OPENAPI: Final = (
    "https://raw.githubusercontent.com/grafana/grafana/main/public/openapi3.json"
)
_CLOUDFLARE_OPENAPI: Final = (
    "https://raw.githubusercontent.com/cloudflare/api-schemas/main/openapi.yaml"
)
_LITELLM_OPENAPI: Final = "https://raw.githubusercontent.com/BerriAI/litellm/main/openapi.json"
_PROMETHEUS_API_DOCS: Final = "https://prometheus.io/docs/prometheus/latest/querying/api/"
_VAULT_HEALTH_DOCS: Final = "https://developer.hashicorp.com/vault/api-docs/system/health"
_CLOSE_MATCH_CUTOFF: Final = 0.6


@dataclass(frozen=True)
class ApiField:
    """One query, body, or path parameter of an HTTP API route."""

    name: str
    location: FieldLocation


@dataclass(frozen=True)
class ApiRouteFields:
    """One HTTP route of a covered API command and its known fields."""

    method: HttpMethod
    path: str
    fields: tuple[ApiField, ...]
    source: str


@dataclass(frozen=True)
class ApiCommandFields:
    """Routes sent by one covered API command (in dry-run plan order)."""

    routes: tuple[ApiRouteFields, ...]


def _f(location: FieldLocation, *names: str) -> tuple[ApiField, ...]:
    return tuple(ApiField(name=name, location=location) for name in names)


API_FIELDS: Final[Mapping[str, ApiCommandFields]] = {
    "ai gateway model info": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/model/info",
                fields=_f("query", "litellm_model_id"),
                source=_LITELLM_OPENAPI,
            ),
        )
    ),
    "argo cd applications list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/v1/applications",
                fields=_f(
                    "query",
                    "name",
                    "refresh",
                    "projects",
                    "resourceVersion",
                    "selector",
                    "repo",
                    "appNamespace",
                    "project",
                ),
                source=_ARGOCD_SWAGGER,
            ),
        )
    ),
    "argo cd applications get": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/v1/applications/{name}",
                fields=(
                    *_f("path", "name"),
                    *_f(
                        "query",
                        "refresh",
                        "projects",
                        "resourceVersion",
                        "selector",
                        "repo",
                        "appNamespace",
                        "project",
                    ),
                ),
                source=_ARGOCD_SWAGGER,
            ),
        )
    ),
    "argo cd applications sync": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="POST",
                path="/api/v1/applications/{name}/sync",
                fields=(
                    *_f("path", "name"),
                    *_f(
                        "body",
                        "revision",
                        "dryRun",
                        "prune",
                        "strategy",
                        "resources",
                        "manifests",
                        "infos",
                        "syncOptions",
                        "retryStrategy",
                        "appNamespace",
                        "project",
                    ),
                ),
                source=_ARGOCD_SWAGGER,
            ),
        )
    ),
    "grafana alert-rules list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/v1/provisioning/alert-rules",
                fields=(),
                source=_GRAFANA_OPENAPI,
            ),
        )
    ),
    "grafana dashboards get": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/dashboards/uid/{uid}",
                fields=_f("path", "uid"),
                source=_GRAFANA_OPENAPI,
            ),
        )
    ),
    "grafana datasources list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/datasources",
                fields=(),
                source=_GRAFANA_OPENAPI,
            ),
        )
    ),
    "prometheus rules list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/v1/rules",
                fields=_f(
                    "query",
                    "type",
                    "rule_name",
                    "rule_group",
                    "file",
                    "exclude_alerts",
                    "match",
                ),
                source=_PROMETHEUS_API_DOCS,
            ),
        )
    ),
    "prometheus targets list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/api/v1/targets",
                fields=_f("query", "state", "scrapePool"),
                source=_PROMETHEUS_API_DOCS,
            ),
        )
    ),
    "cloudflare dns-records list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/client/v4/zones/{zone_id}/dns_records",
                fields=(
                    *_f("path", "zone_id"),
                    *_f(
                        "query",
                        "type",
                        "name",
                        "content",
                        "proxied",
                        "match",
                        "order",
                        "direction",
                        "page",
                        "per_page",
                        "search",
                        "comment",
                        "tag",
                        "tag_match",
                    ),
                ),
                source=_CLOUDFLARE_OPENAPI,
            ),
        )
    ),
    "cloudflare tunnel configurations get": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/client/v4/accounts/{account_id}/cfd_tunnel/{tunnel_id}/configurations",
                fields=_f("path", "account_id", "tunnel_id"),
                source=_CLOUDFLARE_OPENAPI,
            ),
        )
    ),
    "cloudflare access apps list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/client/v4/accounts/{account_id}/access/apps",
                fields=(
                    *_f("path", "account_id"),
                    *_f("query", "name", "domain", "search", "aud", "exact", "page", "per_page"),
                ),
                source=_CLOUDFLARE_OPENAPI,
            ),
        )
    ),
    "cloudflare access apps policies list": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/client/v4/accounts/{account_id}/access/apps/{app_id}/policies",
                fields=(
                    *_f("path", "account_id", "app_id"),
                    *_f("query", "page", "per_page"),
                ),
                source=_CLOUDFLARE_OPENAPI,
            ),
        )
    ),
    "vault health": ApiCommandFields(
        routes=(
            ApiRouteFields(
                method="GET",
                path="/v1/sys/health",
                fields=_f(
                    "query",
                    "standbyok",
                    "perfstandbyok",
                    "activecode",
                    "standbycode",
                    "drsecondarycode",
                    "performancestandbycode",
                    "replicationwaitingcode",
                    "sealedcode",
                    "uninitcode",
                ),
                source=_VAULT_HEALTH_DOCS,
            ),
        )
    ),
}


def _normalize_command_path(command_path: str) -> str:
    words = command_path.split()
    if words and words[0] == "devops":
        words = words[1:]
    return " ".join(words)


def _normalize_option_name(typed: str) -> str:
    return typed.strip().lstrip("-").replace("-", "_").lower()


def _format_sentence(route: ApiRouteFields, field: ApiField) -> str:
    if field.location == "path":
        return f"The option sets the path parameter {field.name} of the route {route.method} {route.path}."
    return f"The option sets the {field.location} field {field.name} of the route {route.method} {route.path}."


def _exact_field_match(
    routes: tuple[ApiRouteFields, ...], candidate: str
) -> tuple[ApiRouteFields, ApiField] | None:
    for route in routes:
        for field in route.fields:
            if field.name.replace("-", "_").lower() == candidate:
                return route, field
    return None


def _close_field_match(
    routes: tuple[ApiRouteFields, ...], candidate: str
) -> tuple[ApiRouteFields, ApiField] | None:
    best_score = -1.0
    best_match: tuple[ApiRouteFields, ApiField] | None = None
    for route in routes:
        by_norm: dict[str, ApiField] = {}
        for field in route.fields:
            by_norm.setdefault(field.name.replace("-", "_").lower(), field)
        if not by_norm:
            continue
        close = difflib.get_close_matches(candidate, list(by_norm), n=1, cutoff=_CLOSE_MATCH_CUTOFF)
        if not close:
            continue
        score = difflib.SequenceMatcher(None, candidate, close[0]).ratio()
        if score > best_score:
            best_score = score
            best_match = (route, by_norm[close[0]])
    return best_match


def api_field_hint(command_path: str, typed: str) -> str | None:
    """Return a sentence naming the API route field closest to `typed`, or `None` (#7812)."""
    entry = API_FIELDS.get(_normalize_command_path(command_path))
    if entry is None:
        return None
    candidate = _normalize_option_name(typed)
    if not candidate:
        return None
    matched = _exact_field_match(entry.routes, candidate) or _close_field_match(
        entry.routes, candidate
    )
    return None if matched is None else _format_sentence(matched[0], matched[1])
