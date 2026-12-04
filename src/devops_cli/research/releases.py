"""Release and end-of-life tracking from Renovate JSON reports and endoflife.date API v1 (#3907)."""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final, Literal
from urllib.parse import quote

import httpx2
from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import CONST_MAX_ERROR_DETAIL_LENGTH
from devops_cli.config.defaults import (
    DEFAULT_RESEARCH_EOL_MAX_RESPONSE_BYTES,
    DEFAULT_VULNERABILITY_LOOKUP_TIMEOUT_SECONDS,
)
from devops_cli.config.settings import load_settings
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.research import InventoryError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.http.public_api import public_api_client, read_json
from devops_cli.research.models import (
    Component,
    EndOfLifeRow,
    Inventory,
    LookupFailure,
    ReleaseReport,
    RenovateReleaseRow,
)
from devops_cli.research.watch import WatchList
from devops_cli.telemetry import trace_span

logger = logging.getLogger(__name__)

_METHOD_GET: Final = "GET"
_STATUS_EOL: Final = "eol"
_STATUS_OK: Final = "ok"
_STATUS_NO_SOURCE: Final = "no source"
_STATUS_LIMIT_REACHED: Final = "limit reached"
_STATUS_FAILED: Final = "failed"
_STATUS_UNKNOWN_CYCLE: Final = "unknown cycle"


class _EndOfLifeRelease(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    cycle: str
    eol_from: str = ""
    is_eol: bool = False


class EndOfLifeAnswer(BaseModel):
    """Parsed `endoflife.date` API v1 answer for one product."""

    model_config = ConfigDict(frozen=True)

    status: Literal["ok", "failed"]
    product: str
    releases: list[_EndOfLifeRelease] = Field(default_factory=list)
    reason: str = ""


class EndOfLifeClient:
    """Read-only HTTP client for `endoflife.date` API v1 (#3907)."""

    PRODUCT_URL: Final = "https://endoflife.date/api/v1/products/{product}"

    def __init__(self, timeout: float = DEFAULT_VULNERABILITY_LOOKUP_TIMEOUT_SECONDS) -> None:
        self._client = public_api_client(timeout)

    def fetch_product(self, product: str) -> EndOfLifeAnswer:
        """Fetch product cycle data from `endoflife.date` without redirects."""
        url = self.PRODUCT_URL.format(product=quote(product, safe=""))
        with trace_span(
            "research.endoflife.fetch",
            attributes={"rpc.system": "http", "rpc.service": "endoflife.date", "product": product},
        ) as span_h:
            try:
                answer = read_json(
                    self._client,
                    _METHOD_GET,
                    url,
                    source="endoflife.date",
                    max_bytes=DEFAULT_RESEARCH_EOL_MAX_RESPONSE_BYTES,
                )
                releases = _parse_v1_releases(answer.data)
            except (httpx2.HTTPError, ValueError) as exc:
                logger.debug("endoflife.date read failed for %s: %s", product, exc)
                span_h.set_attribute("lookup.error", str(exc))
                return EndOfLifeAnswer(
                    status="failed",
                    product=product,
                    reason=str(exc)[:CONST_MAX_ERROR_DETAIL_LENGTH],
                )
            span_h.set_attribute("releases", len(releases))
            return EndOfLifeAnswer(status="ok", product=product, releases=releases)


def _parse_release_item(item: Any) -> _EndOfLifeRelease | None:
    if not isinstance(item, dict):
        return None
    cycle = str(item.get("name") or item.get("cycle") or "").strip()
    if not cycle:
        return None
    raw_eol_from = item.get("eolFrom")
    if raw_eol_from is None and isinstance(item.get("eol"), str):
        raw_eol_from = item["eol"]
    eol_from = str(raw_eol_from) if raw_eol_from else ""
    raw_flag = item.get("isEol")
    is_eol = raw_flag if isinstance(raw_flag, bool) else item.get("eol") is True
    return _EndOfLifeRelease(cycle=cycle, eol_from=eol_from, is_eol=is_eol)


def _parse_v1_releases(data: Any) -> list[_EndOfLifeRelease]:
    if isinstance(data, dict):
        result = data.get("result")
        raw_releases = result.get("releases") if isinstance(result, dict) else data.get("releases")
    elif isinstance(data, list):
        raw_releases = data
    else:
        raise ValidationError("endoflife.date answer is not an object or list")
    if not isinstance(raw_releases, list):
        raise ValidationError("endoflife.date answer holds no releases list")
    return [parsed for item in raw_releases if (parsed := _parse_release_item(item)) is not None]


def _extract_package_files(document: dict[str, Any]) -> list[tuple[str, list[Any]]]:
    groups: list[tuple[str, list[Any]]] = []
    package_files = document.get("packageFiles")
    if isinstance(package_files, dict):
        for entries in package_files.values():
            if not isinstance(entries, list):
                continue
            for pkg_file in entries:
                if isinstance(pkg_file, dict) and isinstance(pkg_file.get("deps"), list):
                    groups.append((str(pkg_file.get("packageFile") or ""), pkg_file["deps"]))
    repos = document.get("repositories")
    if isinstance(repos, dict):
        for repo_doc in repos.values():
            if isinstance(repo_doc, dict):
                groups.extend(_extract_package_files(repo_doc))
    return groups


def _row_from_dep(dep: Any, *, source_file: str) -> RenovateReleaseRow | None:
    if not isinstance(dep, dict):
        return None
    name = str(dep.get("depName") or dep.get("packageName") or "").strip()
    if not name:
        return None
    current = str(dep.get("currentVersion") or dep.get("currentValue") or "").strip()
    updates = dep.get("updates")
    first_update = updates[0] if isinstance(updates, list) and updates else None
    if isinstance(first_update, dict):
        new_version = str(
            first_update.get("newVersion") or first_update.get("newValue") or ""
        ).strip()
        notes = str(
            first_update.get("releaseNotesUrl")
            or first_update.get("changelogUrl")
            or first_update.get("sourceUrl")
            or dep.get("sourceUrl")
            or ""
        ).strip()
    else:
        new_version = str(dep.get("newVersion") or "").strip()
        notes = str(dep.get("releaseNotesUrl") or dep.get("sourceUrl") or "").strip()
    behind = bool(updates) or bool(new_version and new_version != current)
    return RenovateReleaseRow(
        name=name,
        current_version=current,
        new_version=new_version,
        release_notes_url=notes,
        behind=behind,
        source_file=source_file,
    )


def _load_renovate_json(path: Path, *, missing_ok: bool) -> dict[str, Any] | None:
    if not path.is_file():
        if missing_ok:
            return None
        raise InventoryError(f"Renovate report file not found: {path}", details={"file": str(path)})
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InventoryError(
            f"Cannot read Renovate report {path}: {exc}", details={"file": str(path)}
        ) from exc
    if not isinstance(document, dict):
        raise InventoryError(
            f"Renovate report {path} must be a JSON object", details={"file": str(path)}
        )
    return document


def read_renovate_report(path: Path, *, missing_ok: bool = False) -> list[RenovateReleaseRow]:
    """Read dependency rows from a Renovate JSON report file (#3907)."""
    document = _load_renovate_json(path, missing_ok=missing_ok)
    if document is None:
        return []
    rows = [
        row
        for src_file, deps in _extract_package_files(document)
        for dep in deps
        if (row := _row_from_dep(dep, source_file=src_file)) is not None
    ]
    top_deps = document.get("dependencies")
    if isinstance(top_deps, list):
        for dep in top_deps:
            src_file = str(dep.get("sourceFile") or "") if isinstance(dep, dict) else ""
            if row := _row_from_dep(dep, source_file=src_file):
                rows.append(row)
    return rows


def _eol_product_for(component: Component, watch: WatchList) -> str | None:
    if entry := watch.entry_of(component.ecosystem, component.name):
        return entry.eol
    for pin in watch.pin:
        if pin.name == component.name and pin.eol is not None:
            return pin.eol
    return None


def release_requests(
    inventory: Inventory,
    watch: WatchList,
    *,
    max_requests_per_sweep: int | None = None,
) -> list[PlannedRequest]:
    """List planned `endoflife.date` requests for a dry run, without issuing network calls."""
    limit = (
        load_settings().research.max_requests_per_sweep
        if max_requests_per_sweep is None
        else max_requests_per_sweep
    )
    products: list[str] = []
    seen: set[str] = set()
    for component in inventory.components:
        product = _eol_product_for(component, watch)
        if product and product not in seen:
            seen.add(product)
            products.append(product)
            if len(products) >= limit:
                break
    return [
        PlannedRequest(
            method=_METHOD_GET,
            target=EndOfLifeClient.PRODUCT_URL.format(product=quote(product, safe="")),
        )
        for product in products
    ]


def _match_cycle(releases: list[_EndOfLifeRelease], version: str) -> _EndOfLifeRelease | None:
    normalized = version.strip().lstrip("v")
    if not normalized:
        return None
    matches = [
        rel
        for rel in releases
        if normalized == rel.cycle.lstrip("v")
        or normalized.startswith(f"{rel.cycle.lstrip('v')}.")
        or normalized.startswith(f"{rel.cycle.lstrip('v')}-")
    ]
    return max(matches, key=lambda rel: len(rel.cycle), default=None)


def _is_cycle_eol(release: _EndOfLifeRelease, *, today: date) -> bool:
    if release.is_eol:
        return True
    if not release.eol_from:
        return False
    try:
        eol_date = date.fromisoformat(release.eol_from[:10])
    except ValueError:
        return False
    return eol_date <= today


def _evaluate_component_eol(
    component: Component,
    product: str | None,
    answer: EndOfLifeAnswer | None,
    *,
    limit_reached: bool,
    today: date,
) -> EndOfLifeRow:
    if product is None:
        return EndOfLifeRow(
            ecosystem=component.ecosystem,
            name=component.name,
            version=component.version,
            status=_STATUS_NO_SOURCE,
        )
    if answer is None:
        return EndOfLifeRow(
            ecosystem=component.ecosystem,
            name=component.name,
            version=component.version,
            product=product,
            status=_STATUS_LIMIT_REACHED if limit_reached else _STATUS_FAILED,
        )
    if answer.status == "failed":
        return EndOfLifeRow(
            ecosystem=component.ecosystem,
            name=component.name,
            version=component.version,
            product=product,
            status=_STATUS_FAILED,
            reason=answer.reason,
        )
    matched = _match_cycle(answer.releases, component.version)
    if matched is None:
        return EndOfLifeRow(
            ecosystem=component.ecosystem,
            name=component.name,
            version=component.version,
            product=product,
            status=_STATUS_UNKNOWN_CYCLE,
        )
    past_eol = _is_cycle_eol(matched, today=today)
    return EndOfLifeRow(
        ecosystem=component.ecosystem,
        name=component.name,
        version=component.version,
        product=product,
        eol_from=matched.eol_from,
        is_eol=past_eol,
        status=_STATUS_EOL if past_eol else _STATUS_OK,
    )


def build_release_report(
    inventory: Inventory,
    *,
    watch: WatchList,
    report_path: Path | None = None,
    missing_report_ok: bool = True,
    eol_client: EndOfLifeClient | None = None,
    max_requests_per_sweep: int | None = None,
    today: date | None = None,
) -> ReleaseReport:
    """Build combined Renovate release and `endoflife.date` EOL report for `inventory` (#3907)."""
    limit = (
        load_settings().research.max_requests_per_sweep
        if max_requests_per_sweep is None
        else max_requests_per_sweep
    )
    renovate_rows = (
        read_renovate_report(report_path, missing_ok=missing_report_ok)
        if report_path is not None
        else []
    )
    client = eol_client or EndOfLifeClient()
    cache: dict[str, EndOfLifeAnswer] = {}
    requests_made = 0
    limit_reached = False
    failures: list[LookupFailure] = []
    eol_rows: list[EndOfLifeRow] = []
    check_date = today or datetime.now(tz=UTC).date()

    for component in inventory.components:
        product = _eol_product_for(component, watch)
        answer: EndOfLifeAnswer | None = None
        component_limited = False
        if product is not None:
            if product in cache:
                answer = cache[product]
            elif requests_made >= limit:
                limit_reached = True
                component_limited = True
            else:
                answer = client.fetch_product(product)
                cache[product] = answer
                requests_made += 1
                if answer.status == "failed":
                    failures.append(
                        LookupFailure(
                            ecosystem=component.ecosystem,
                            name=component.name,
                            version=component.version,
                            advisory_id="",
                            reason=answer.reason,
                        )
                    )
        eol_rows.append(
            _evaluate_component_eol(
                component,
                product,
                answer,
                limit_reached=component_limited,
                today=check_date,
            )
        )
    return ReleaseReport(
        renovate=renovate_rows,
        eol=eol_rows,
        failures=failures,
        requests_made=requests_made,
        request_limit=limit,
        limit_reached=limit_reached,
    )
