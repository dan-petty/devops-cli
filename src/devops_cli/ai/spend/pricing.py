"""Pricing registry for AI model token costs and open-source industrial rates."""

from __future__ import annotations

import functools
import ipaddress
import json
import logging
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, NamedTuple
from urllib.parse import urlsplit

from devops_cli.ai.spend.models import ModelPricing
from devops_cli.config.constants import (
    CONST_AI_GATEWAY_HOSTED_MODELS,
    CONST_AI_GATEWAY_LOCAL_GROUPS,
    CONST_AI_GATEWAY_PROVIDER,
    CONST_AI_GATEWAY_VIRTUAL_MODELS,
    CONST_GENAI_PRICES_LITELLM_PROVIDER,
    CONST_LOCAL_PROVIDER_NAMES,
    CONST_LOCAL_TRANSPORT_LABELS,
    CONST_PRICING_SOURCE_LOCAL,
    CONST_PRICING_SOURCE_UNKNOWN,
)
from devops_cli.config.defaults import (
    DEFAULT_AI_PRICING_OVERRIDES_FILENAME,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.core.repo import resolve_review_data_path
from devops_cli.exceptions.validation import ValidationError
from devops_cli.lang import MESSAGES

if TYPE_CHECKING:
    from devops_cli.http.egress import EgressLevel

logger = logging.getLogger(__name__)

# What genai-prices raises for a model it cannot price: LookupError for a model or provider it
# does not know, ValueError for a price in a snapshot that is not valid.
_GENAI_PRICES_UNPRICED_ERRORS: tuple[type[Exception], ...] = (LookupError, ValueError)

_HOSTED_GROUP_PRICE_SOURCE = "builtin:hosted_group_prices"
# DeepSeek V4.1 Flash 1214 through OpenRouter with fp8 weights and `data_collection: deny`
# (llm/gateway/config.yaml of the environment tree). The rates are the bound that the order-1
# deployment of the group enforces (#10043). Its `provider.max_price` is 0.1 USD for prompt tokens
# and 0.5 USD for completion tokens per million, so OpenRouter sends no call to an endpoint that
# charges more, and the billed cost of these tokens is at most the configured cost. `max_price` has
# no cache-read field, so nothing enforces the cache-read rate. It is the highest one of the
# endpoints inside the bound on 2026-12-16 (0.007 USD at inference-net/fp8). When an endpoint
# inside the bound charges more for cache reads, `reconcile-openrouter` fails the model, and the
# rates must be read again. The bound is the smallest that leaves three providers when no discount
# applies: on 2026-12-16, 8 of the 16 fp8 endpoints in the OpenRouter API
# /api/v1/models/deepseek/deepseek-v4.1-flash-1214/endpoints were inside it, of 7 providers, and
# 4 providers stay at the list price. The rates are an upper bound, because the billed cost
# depends on the endpoints that win the traffic: on 2026-12-15, nine endpoints served the group
# and OpenRouter billed 3.5938 USD for tokens that cost 5.2244 USD at these rates. Until then the
# price held the rates of deepinfra/fp8/flex, 0.0784, 0.2352 and 0.002352 USD. That endpoint
# belongs to the snapshot deepseek-v4.1-flash-1017, which #10194 renamed. The 1214 snapshot has
# existed since 2026-12-14 and has no flex endpoint, so these rates fit no endpoint of it, and at
# the old rates only tenstorrent/fp8 stays inside the bound. The model_info of the order-1
# deployment holds the same three rates.
_DEEPSEEK_V4_1_FLASH_1214_PRICE = ModelPricing(
    prompt_usd_per_million=0.1,
    cache_read_usd_per_million=0.007,
    completion_usd_per_million=0.5,
    upper_bound=True,
    source=_HOSTED_GROUP_PRICE_SOURCE,
)
# The rates of the endpoint deepinfra/fp8/flex of the snapshot deepseek-v4.1-flash-1017 in the
# OpenRouter API on 2026-11-11. The cost that OpenRouter reported for the calls of the gateway from
# 2026-11-08 to 2026-11-11 is within 7% of these rates, and 94% of their prompt tokens came from
# the cache of the provider (#4403). They are the price of the route `:floor`, which the gateway
# used until 2026-11-16 (#5978). The key of that route stays, so the spend records of that time
# keep their price.
_DEEPSEEK_V4_1_FLASH_1214_FLOOR_PRICE = ModelPricing(
    prompt_usd_per_million=0.0784,
    cache_read_usd_per_million=0.002352,
    completion_usd_per_million=0.2352,
    source=_HOSTED_GROUP_PRICE_SOURCE,
)
# The Jev price of k8s/README.md of dan-petty/homelab, read on 2026-11-15: 0.042 USD per million input tokens and no
# charge for the output (#4296). Jev is no gateway group, and genai-prices does not know it.
_JEV_PRICE = ModelPricing(
    prompt_usd_per_million=0.042,
    completion_usd_per_million=0.0,
    source=_HOSTED_GROUP_PRICE_SOURCE,
)
# The list price of the undated model in the OpenRouter API on 2026-11-13. Its group is the
# fallback of the dated group (#5564), and the model is also order 2 of the dated group (#5990).
# The price is meant as an upper bound: the endpoints that served the group charged less, for
# example deepinfra/fp8/flex at 0.112, 0.336 and 0.00336 USD on 2026-12-09 (#9244). The gateway
# enforces no bound (no `provider.max_price`), and on 2026-12-10 some fp8 endpoints of the model
# charged more: parasail/fast 0.45 and 1.8 USD, crusoe/fp8/fast 0.58 and 2.4 USD, and cache reads
# up to 0.03 USD at featherless/fp8. When OpenRouter routes the group to such an endpoint,
# `reconcile-openrouter` fails the model, and the rates must be read again.
_DEEPSEEK_V4_1_FLASH_PRICE = ModelPricing(
    prompt_usd_per_million=0.3,
    cache_read_usd_per_million=0.006,
    completion_usd_per_million=1.2,
    upper_bound=True,
    source=_HOSTED_GROUP_PRICE_SOURCE,
)
# OpenRouter list rates on 2026-11-13 for the Qwen trial groups (#5568). `auto-code` keeps no
# fixed entry here so LiteLLM records the billed cost per call without an upper-bound mask.
_QWEN3_8_FLASH_PRICE = ModelPricing(
    prompt_usd_per_million=0.15,
    cache_read_usd_per_million=0.016,
    completion_usd_per_million=0.47,
    source=_HOSTED_GROUP_PRICE_SOURCE,
)
_QWEN3_8_MAX_0902_PRICE = ModelPricing(
    prompt_usd_per_million=2.0,
    cache_read_usd_per_million=0.25,
    completion_usd_per_million=6.0,
    source=_HOSTED_GROUP_PRICE_SOURCE,
)
# The price of each hosted gateway group that genai-prices does not price, under the route name
# and under the deployment model of each deployment of the group. Both chat calls and gateway
# agent runs read the deployment model from the gateway's served-model response header, falling back
# to the reply-body route name when the response carries no header (#6002). The model_info of each
# deployment of the gateway config of the environment tree holds the same rates.
# The group deepseek-v4.1-flash-1214 has two deployments (#5990). A price in `ai.price_overrides` or
# in the file of `set-price` wins over this one.
_HOSTED_GROUP_PRICES: Mapping[str, ModelPricing] = MappingProxyType(
    {
        "deepseek-v4.1-flash-1214": _DEEPSEEK_V4_1_FLASH_1214_PRICE,
        "openrouter/deepseek/deepseek-v4.1-flash-1214:floor": _DEEPSEEK_V4_1_FLASH_1214_FLOOR_PRICE,
        "openrouter/deepseek/deepseek-v4.1-flash-1214": _DEEPSEEK_V4_1_FLASH_1214_PRICE,
        "deepseek-v4.1-flash": _DEEPSEEK_V4_1_FLASH_PRICE,
        "openrouter/deepseek/deepseek-v4.1-flash": _DEEPSEEK_V4_1_FLASH_PRICE,
        "qwen3.8-flash": _QWEN3_8_FLASH_PRICE,
        "openrouter/qwen/qwen3.8-flash": _QWEN3_8_FLASH_PRICE,
        "qwen3.8-max-0902": _QWEN3_8_MAX_0902_PRICE,
        "openrouter/qwen/qwen3.8-max-0902": _QWEN3_8_MAX_0902_PRICE,
        "typesafe/jev-1.14": _JEV_PRICE,
    }
)


class UpdatePricingResult(NamedTuple):
    """Result summary of a pricing snapshot update."""

    source_model_count: int
    merged_model_count: int


class RequestCost(NamedTuple):
    """The cost of one request, and where its price came from (#1672).

    `pricing_source` is `local`, the source of a price override, `genai_prices:<provider>`, or
    `unknown` for a hosted model that neither genai-prices nor an override prices.
    """

    cost_usd: float
    pricing_source: str


def _get_installed_genai_prices_version() -> str:
    """Return the installed package version of genai-prices."""
    import importlib.metadata

    try:
        return importlib.metadata.version("genai-prices")
    except importlib.metadata.PackageNotFoundError:
        return ""


def _preprocess_raw_providers(
    raw_providers: list[Any], bundled_providers: Sequence[Any]
) -> list[Any]:
    """Ensure raw provider dicts have name and api_pattern if overriding a bundled provider."""
    bundled_by_id = {p.id: p for p in bundled_providers}
    preprocessed: list[Any] = []
    for item in raw_providers:
        if isinstance(item, dict) and "id" in item and item["id"] in bundled_by_id:
            bp = bundled_by_id[item["id"]]
            entry = dict(item)
            if not entry.get("name"):
                entry["name"] = bp.name
            if not entry.get("api_pattern"):
                entry["api_pattern"] = bp.api_pattern
            preprocessed.append(entry)
        else:
            preprocessed.append(item)
    return preprocessed


def _merge_single_provider(file_p: Any, bundled_p: Any) -> Any:
    """Merge a file-supplied Provider with a bundled Provider field by field."""
    from genai_prices.types import Provider

    file_model_ids = {m.id for m in file_p.models}
    merged_models = list(file_p.models) + [
        m for m in bundled_p.models if m.id not in file_model_ids
    ]
    kwargs: dict[str, Any] = {"id": file_p.id, "models": merged_models}
    fields = (
        "name",
        "api_pattern",
        "pricing_urls",
        "description",
        "price_comments",
        "model_match",
        "provider_match",
        "extractors",
        "fallback_model_providers",
    )
    for field_name in fields:
        val = getattr(file_p, field_name, None)
        kwargs[field_name] = val if val is not None else getattr(bundled_p, field_name, None)
    return Provider(**kwargs)


def _merge_providers(file_providers: Sequence[Any], bundled_providers: Sequence[Any]) -> list[Any]:
    """Merge file providers onto bundled providers following priority rules."""
    file_by_id = {p.id: p for p in file_providers}
    merged: list[Any] = []
    seen_ids: set[str] = set()

    for bundled_p in bundled_providers:
        seen_ids.add(bundled_p.id)
        if bundled_p.id in file_by_id:
            merged.append(_merge_single_provider(file_by_id[bundled_p.id], bundled_p))
        else:
            merged.append(bundled_p)

    for file_p in file_providers:
        if file_p.id not in seen_ids:
            merged.append(file_p)

    return merged


def _parse_snapshot_fetch_time(raw_snap: dict[str, Any]) -> datetime:
    """Parse recorded fetch timestamp from snapshot payload, defaulting to UTC now."""
    val = raw_snap.get("fetched_at") or raw_snap.get("fetch_time") or raw_snap.get("timestamp")
    if val:
        try:
            if isinstance(val, (int, float)):
                return datetime.fromtimestamp(val, tz=UTC)
            return datetime.fromisoformat(str(val))
        except ValueError, TypeError:
            pass
    return datetime.now(tz=UTC)


def _normalize_model_name(model: str) -> str:
    """Normalize model identifier by stripping vendor prefixes and tag suffixes."""
    clean = model.strip().lower()
    if "/" in clean:
        clean = clean.split("/")[-1]
    if clean.endswith(":latest"):
        clean = clean.removesuffix(":latest")
    return clean


_PARAM_SIZE_RE = re.compile(
    r"(?:^|[-_:a-z])(?:(?P<factor>\d+)x)?"
    r"(?:(?P<billions>\d+(?:\.\d+)?)b|(?P<millions>\d{2,})m)(?:\b|[-_:])"
)


def _extract_param_size_b(model: str) -> float | None:
    """Extract parameter count in billions from a model name, e.g. '70b' -> 70.0, '270m' -> 0.27."""
    match = _PARAM_SIZE_RE.search(model.lower())
    if not match:
        return None
    if match["billions"] is not None:
        size_b = float(match["billions"])
    else:
        size_b = float(match["millions"]) / 1000.0
    if match["factor"] is not None:
        size_b *= int(match["factor"])
    return size_b


def _is_local_provider(provider: str | None) -> bool:
    return bool(provider and provider.strip().lower() in CONST_LOCAL_PROVIDER_NAMES)


def is_local_tier(name: str) -> bool:
    """Whether `name` is a local gateway group or an Ollama model, the local tiers that
    `roadmap.implement.ladder` accepts and the groups that a local deployment answers (#4886).
    The model call slots of the Service read the tier of a call from it (#9272)."""
    return (
        name.startswith("local/")
        or name
        in (
            *CONST_AI_GATEWAY_VIRTUAL_MODELS,
            *CONST_AI_GATEWAY_LOCAL_GROUPS,
        )
        or name.startswith(("ollama:", "ollama/", "ollama_chat/"))
    )


class _SettingsOnce:
    """The settings of one call of `is_local`, loaded on first use and then kept (#1420).

    One request asks about one to several hosts, and each host that its address or name does not
    decide is checked against the configured domains and AI servers. Loading the settings once
    for the call, and only when a host needs them, keeps the cost of a request to one load. None
    when the settings cannot load: then no configured host counts as local.
    """

    @functools.cached_property
    def value(self) -> Settings | None:
        try:
            return load_settings()
        except Exception:  # noqa: BLE001
            return None


def _is_configured_cluster_host(host: str, settings: Settings) -> bool:
    """Check if host matches configured Kubernetes or Cloudflare cluster domain."""
    import dns.exception

    from devops_cli.core.dns_names import is_at_or_under

    for domain in (settings.k8s.domain, settings.cloudflare.domain):
        if not domain:
            continue
        try:
            if is_at_or_under(host, domain):
                return True
        except dns.exception.DNSException:
            continue
    return False


def _is_configured_ai_server_host(host: str, settings: Settings) -> bool:
    """Check if host matches any configured AI endpoints in settings."""
    candidates = (
        settings.ai.gateway_url,
        settings.ai.api_base_url,
        *settings.ai.ollama_urls,
    )
    from devops_cli.http.urls import extract_domain_target

    for cand in candidates:
        if not cand:
            continue
        cand_host = extract_domain_target(cand.strip().lower())
        if cand_host and cand_host == host:
            return True
    return False


def _is_local_host(host: str, settings: _SettingsOnce | None = None) -> bool:
    from devops_cli.core.dns_names import is_public_dns_name

    clean = urlsplit(f"//{host}").hostname or host
    try:
        ip = ipaddress.ip_address(clean)
        if ip.is_loopback or ip.is_private:
            return True
    except ValueError:
        if not is_public_dns_name(host):
            return True
    loaded = (settings or _SettingsOnce()).value
    if loaded is None:
        return False
    return _is_configured_cluster_host(host, loaded) or _is_configured_ai_server_host(host, loaded)


def _is_local_transport(clean: str) -> bool:
    if clean in CONST_LOCAL_TRANSPORT_LABELS or clean == "unix":
        return True
    try:
        return urlsplit(clean).scheme == "http+unix"
    except ValueError:
        return False


def _is_loopback_address(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _is_local_domain(host: str) -> bool:
    import dns.exception

    from devops_cli.core.dns_names import is_at_or_under

    try:
        return is_at_or_under(host, "local")
    except dns.exception.DNSException:
        return False


def _is_cluster_or_configured_host(host: str, settings: _SettingsOnce | None) -> bool:
    loaded = (settings or _SettingsOnce()).value
    if loaded is None:
        return False
    if loaded.k8s.domain:
        import dns.exception

        from devops_cli.core.dns_names import is_at_or_under

        try:
            if is_at_or_under(host, loaded.k8s.domain):
                return True
        except dns.exception.DNSException:
            pass
    return _is_configured_ai_server_host(host, loaded)


def _is_single_api_base_local(clean: str, settings: _SettingsOnce | None) -> bool:
    if not clean:
        return False
    if _is_local_transport(clean):
        return True
    from devops_cli.http.urls import extract_domain_target

    host = extract_domain_target(clean)
    if not host:
        return False
    if _is_local_domain(host):
        return True
    if _is_loopback_address(host):
        return True
    return _is_cluster_or_configured_host(host, settings)


def _is_local_api_base(server: str | None, settings: _SettingsOnce | None = None) -> bool:
    """Whether `server` is a local api_base: a *.local host, loopback address, or local transport.

    All traffic routed to a *.local api_base counts as local savings. All requests not routed
    to a *.local api_base count as spend (#1631).
    """
    if not server:
        return False
    clean = server.strip().lower()
    if "," in clean:
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        return bool(parts) and all(_is_single_api_base_local(p, settings) for p in parts)
    return _is_single_api_base_local(clean, settings)


def _is_single_server_local(server: str, settings: _SettingsOnce) -> bool:
    clean = server.strip().lower()
    if not clean:
        return False
    if clean in CONST_LOCAL_TRANSPORT_LABELS:
        return True
    # An old ledger row can hold a value that urlsplit cannot read (#2462).
    try:
        if urlsplit(clean).scheme == "http+unix":
            return True
    except ValueError:
        pass
    from devops_cli.http.urls import extract_domain_target

    host = extract_domain_target(clean)
    if host and _is_local_host(host, settings):
        return True
    return False


def _is_local_server(server: str | None, settings: _SettingsOnce) -> bool:
    if not server:
        return False
    clean = server.strip().lower()
    if "," in clean:
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        return bool(parts) and all(_is_single_server_local(p, settings) for p in parts)
    return _is_single_server_local(clean, settings)


def _is_local_gateway_configured(settings: _SettingsOnce) -> bool:
    """Check if configured AI gateway endpoint resolves to local/cluster infrastructure."""
    loaded = settings.value
    if loaded is None:
        return False
    gw_url = loaded.ai.gateway_url or loaded.ai.api_base_url
    return bool(gw_url) and _is_local_server(gw_url, settings)


def _is_local_gateway_call(
    server: str | None,
    served_model: str | None,
    model: str | None,
    settings: _SettingsOnce,
) -> bool:
    named = served_model.strip() if served_model else ""
    if named:
        return is_local_tier(named)
    asked = model.strip() if model else ""
    if asked:
        if is_local_tier(asked):
            return True
        if not server and asked not in CONST_AI_GATEWAY_HOSTED_MODELS:
            return _is_local_gateway_configured(settings)
        return False
    if not server:
        return _is_local_gateway_configured(settings)
    return _is_local_api_base(server, settings)


def _authority_matches_host_port(authority: str, target_host: str, target_port: int | None) -> bool:
    from devops_cli.http.urls import read_url_or_authority

    parsed = read_url_or_authority(authority)
    if not parsed or not parsed.hostname or parsed.hostname.lower() != target_host:
        return False
    return target_port is None or parsed.port is None or target_port == parsed.port


def _is_configured_gateway(target_host: str, target_port: int | None, settings: Settings) -> bool:
    gw_urls = [settings.ai.gateway_url]
    if settings.ai.provider == CONST_AI_GATEWAY_PROVIDER and settings.ai.api_base_url:
        gw_urls.append(settings.ai.api_base_url)
    return any(gw and _authority_matches_host_port(gw, target_host, target_port) for gw in gw_urls)


def is_gateway_server(
    target: str | None,
    settings: _SettingsOnce | None = None,
) -> bool:
    """Whether target points to the AI gateway proxy itself, rather than a serving backend (#5867)."""
    if not target or "," in target:
        return False
    from devops_cli.http.urls import read_url_or_authority

    parsed = read_url_or_authority(target)
    if not parsed or not parsed.hostname:
        return False
    target_host = parsed.hostname.lower()
    try:
        target_port = parsed.port
    except ValueError:
        target_port = None

    if target_host == "llm-gateway" or target_host.startswith("llm-gateway."):
        return True

    loaded = (settings or _SettingsOnce()).value
    if loaded is not None and _is_configured_gateway(target_host, target_port, loaded):
        return True

    return False


def is_local(
    server: str | None = None,
    provider: str | None = None,
    served_by: str | None = None,
    served_model: str | None = None,
    model: str | None = None,
) -> bool:
    """Return True if the call ran on local hardware.

    All traffic routed to a *.local api_base counts as local savings. All requests not routed
    to a *.local api_base count as spend (#1631). When the reply names `served_by`, that
    backend api_base decides, unless `served_by` points to the gateway proxy itself (#5867).
    For a gateway call with no backend named, `served_model` or `model` decides: a local tier
    routes to a local cluster backend (*.local), while hosted and cloud models do not (#3656).
    """
    settings = _SettingsOnce()
    if served_by and served_by.strip() and not is_gateway_server(served_by, settings):
        return _is_local_api_base(served_by, settings)

    if provider is not None and provider.strip().lower() == CONST_AI_GATEWAY_PROVIDER:
        return _is_local_gateway_call(server, served_model, model, settings)

    if provider is None and (
        (server and is_gateway_server(server, settings))
        or (served_by and is_gateway_server(served_by, settings))
    ):
        return _is_local_gateway_call(server, served_model, model, settings)

    if _is_local_provider(provider):
        return _is_local_api_base(server, settings) if server else True

    return _is_local_server(server, settings) if server else False


def _candidate_models(model: str) -> tuple[str, ...]:
    clean = model.strip().lower()
    norm = _normalize_model_name(model)
    candidates = [clean]
    if norm != clean:
        candidates.append(norm)
    colon_to_dash = norm.replace(":", "-")
    if colon_to_dash not in candidates:
        candidates.append(colon_to_dash)
    return tuple(candidates)


def _query_genai_prices(
    model: str,
    provider: str | None = None,
    request_timestamp: datetime | None = None,
) -> ModelPricing | None:
    import genai_prices

    usage = genai_prices.Usage(input_tokens=1_000, output_tokens=1_000)
    candidates = _candidate_models(model)
    prov_id = provider.strip().lower() if provider else None
    for cand in candidates:
        try:
            p = genai_prices.calc_price(
                usage,
                cand,
                provider_id=prov_id,
                genai_request_timestamp=request_timestamp,
            )
            return ModelPricing(
                prompt_usd_per_million=round(float(p.input_price) * 1_000.0, 6),
                completion_usd_per_million=round(float(p.output_price) * 1_000.0, 6),
                source=f"genai_prices:{p.provider.id}",
            )
        except _GENAI_PRICES_UNPRICED_ERRORS:
            continue
    if prov_id is not None:
        for cand in candidates:
            try:
                p = genai_prices.calc_price(
                    usage,
                    cand,
                    genai_request_timestamp=request_timestamp,
                )
                return ModelPricing(
                    prompt_usd_per_million=round(float(p.input_price) * 1_000.0, 6),
                    completion_usd_per_million=round(float(p.output_price) * 1_000.0, 6),
                    source=f"genai_prices:{p.provider.id}",
                )
            except _GENAI_PRICES_UNPRICED_ERRORS:
                continue
    return None


class PricingRegistry:
    """Registry maintaining AI model pricing with genai-prices and custom overrides."""

    def __init__(self, data_dir: Path | None = None, settings: Settings | None = None) -> None:
        """Build the registry on `data_dir`, else on the data directory of the settings.

        The prices of `ai.price_overrides` come from `settings`, else from the loaded settings
        when `data_dir` is None. A registry on a `data_dir` with no `settings` reads no setting.
        """
        if data_dir is not None:
            self.data_dir = Path(data_dir)
        else:
            settings = settings or load_settings()
            # Beside the spend ledger, which a review records into too (#972).
            self.data_dir = resolve_review_data_path(Path(settings.data.dir))
        self.ai_dir = self.data_dir / "ai"
        self.overrides_path = self.ai_dir / DEFAULT_AI_PRICING_OVERRIDES_FILENAME
        self.snapshot_path = self.ai_dir / "pricing_snapshot.json"
        self._catalog: dict[str, ModelPricing] = {}
        # The prices that a person set (the file) and the prices that the settings hold. The file
        # wins for one model, and `set-price` saves only the first, so the settings stay the
        # owner of their prices (#4242).
        self._overrides: dict[str, ModelPricing] = {}
        self._configured_overrides: dict[str, ModelPricing] = {}
        self._pricing_cache: dict[str, ModelPricing] = {}
        # The unpriced models already warned about. A process keeps one registry, so it warns
        # once for each model (#1672).
        self._warned_unpriced: set[tuple[str, ...]] = set()
        if settings is not None:
            self._configured_overrides = {
                name.strip().lower(): ModelPricing(
                    prompt_usd_per_million=price.prompt_usd_per_million,
                    completion_usd_per_million=price.completion_usd_per_million,
                    cache_read_usd_per_million=price.cache_read_usd_per_million,
                    source="settings:ai.price_overrides",
                )
                for name, price in settings.ai.price_overrides.items()
            }
        self._load_local_data()

    def _load_local_data(self) -> None:
        """Load user-defined pricing overrides and cached remote snapshot if present."""
        self._load_persisted_snapshot()
        self._load_persisted_overrides()

    def _load_persisted_snapshot(self) -> None:
        """Load cached snapshot from disk to restore previously updated prices."""
        if not self.snapshot_path.is_file():
            return

        def _warn_ignored(reason: str) -> None:
            logger.warning(
                "Ignoring pricing snapshot %s (%s). To clear it, run 'devops ai cost update-pricing --reset'.",
                self.snapshot_path,
                reason,
            )

        try:
            content = self.snapshot_path.read_text(encoding="utf-8")
            raw_snap = json.loads(content)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            _warn_ignored(f"unreadable: {exc}")
            return

        if not isinstance(raw_snap, dict):
            _warn_ignored("old format (missing metadata wrapper)")
            return

        recorded_version = raw_snap.get("genai_prices_version") or raw_snap.get("version")
        if not recorded_version:
            _warn_ignored("missing genai-prices version")
            return

        installed_version = _get_installed_genai_prices_version()
        if recorded_version != installed_version:
            _warn_ignored(
                f"stale (recorded version {recorded_version} != installed version {installed_version})"
            )
            return

        raw_providers = raw_snap.get("providers")
        if not isinstance(raw_providers, list):
            _warn_ignored("missing or invalid providers list")
            return

        fetch_time = _parse_snapshot_fetch_time(raw_snap)

        try:
            from genai_prices.data_snapshot import (
                DataSnapshot,
                _bundled_snapshot,
                set_custom_snapshot,
            )
            from genai_prices.types import _providers_from_raw

            bundled = _bundled_snapshot()
            preprocessed = _preprocess_raw_providers(raw_providers, bundled.providers)
            file_providers = _providers_from_raw(preprocessed)
            merged = _merge_providers(file_providers, bundled.providers)
            snapshot = DataSnapshot(providers=merged, from_auto_update=True, timestamp=fetch_time)
            set_custom_snapshot(snapshot)
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            _warn_ignored(f"failed to parse providers: {exc}")

    def _load_persisted_overrides(self) -> None:
        """Load the user custom pricing overrides file, keeping each valid entry."""
        if not self.overrides_path.is_file():
            return
        try:
            raw = json.loads(self.overrides_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring pricing override file %s: %s", self.overrides_path, exc)
            return
        if not isinstance(raw, dict):
            logger.warning(
                "Ignoring pricing override file %s: the content is no JSON object",
                self.overrides_path,
            )
            return
        for name, entry in raw.items():
            try:
                pricing = ModelPricing.model_validate(entry)
            except ValueError as exc:
                logger.warning(
                    "Ignoring invalid pricing override for '%s' in %s: %s",
                    name,
                    self.overrides_path,
                    exc,
                )
                continue
            self._overrides[name.lower()] = pricing

    def _get_override_pricing(self, model: str, server: str | None) -> ModelPricing | None:
        """Resolve the price of a hosted group or a custom pricing override, for model or server.

        The file of `set-price` wins over `ai.price_overrides`, and both win over the built-in
        price of a hosted group.
        """
        overrides = {**_HOSTED_GROUP_PRICES, **self._configured_overrides, **self._overrides}
        m_key = model.strip().lower()
        if m_key in overrides:
            return overrides[m_key]
        norm_key = _normalize_model_name(model)
        if norm_key in overrides:
            return overrides[norm_key]
        if server:
            srv_pricing = overrides.get(server.strip().lower())
            if srv_pricing is not None:
                return srv_pricing
        return None

    def get_pricing(
        self,
        model: str,
        server: str | None = None,
        provider: str | None = None,
        request_timestamp: datetime | None = None,
        served_by: str | None = None,
    ) -> ModelPricing:
        """Resolve token pricing in priority order: local zero-cost, overrides, genai-prices lookup.

        A local call costs nothing, whatever override names its model or server, so its tokens
        count in local savings and never as spend (#1631).
        """
        if is_local(server=server, provider=provider, served_by=served_by, model=model):
            return ModelPricing(
                prompt_usd_per_million=0.0,
                completion_usd_per_million=0.0,
                source=CONST_PRICING_SOURCE_LOCAL,
            )

        override = self._get_override_pricing(model, server)
        if override is not None:
            return override

        prov_clean = provider.strip().lower() if provider else ""
        cache_key = f"{prov_clean}:{model.strip().lower()}"
        if request_timestamp is None and cache_key in self._pricing_cache:
            return self._pricing_cache[cache_key]

        resolved = _query_genai_prices(
            model, provider=provider, request_timestamp=request_timestamp
        )
        pricing = resolved or ModelPricing(
            prompt_usd_per_million=0.0,
            completion_usd_per_million=0.0,
            source=CONST_PRICING_SOURCE_UNKNOWN,
        )
        if request_timestamp is None:
            self._pricing_cache[cache_key] = pricing
        return pricing

    def _warn_unpriced_once(self, key: tuple[str, ...], message: str) -> None:
        """Log `message` as a warning, once for each `key` in the life of the registry."""
        if key in self._warned_unpriced:
            return
        self._warned_unpriced.add(key)
        logger.warning(message)

    def price_reference(
        self, model: str, *, setting: str, kind: str, provider: str
    ) -> ModelPricing | None:
        """The hosted price of a reference model that prices local `kind` tokens.

        None when neither genai-prices nor a price override prices `model`. The registry then
        logs one warning that names the model and `setting`, the option or setting that chose
        it, so a typo cannot make the local savings $0 with no sign (#1672).
        """
        pricing = self.get_pricing(model, provider=provider)
        if pricing.source != CONST_PRICING_SOURCE_UNKNOWN:
            return pricing
        self._warn_unpriced_once(
            ("reference", setting, model.strip().lower()),
            MESSAGES.ai.reference_model_unpriced.format(
                model=model, setting=setting, provider=provider, kind=kind
            ),
        )
        return None

    @staticmethod
    def _genai_prices_cost(
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        provider: str | None,
        request_timestamp: datetime | None,
        cache_read_tokens: int = 0,
        cache_write_tokens: int = 0,
    ) -> RequestCost | None:
        """The cost of the request at genai-prices' price for its tokens and timestamp; None when
        genai-prices cannot price the model. genai-prices counts the cache reads and the cache
        writes inside `input_tokens`, and prices each at the cache rate of the model."""
        import genai_prices

        usage = genai_prices.Usage(
            input_tokens=prompt_tokens,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
            output_tokens=completion_tokens,
        )
        candidates = _candidate_models(model)
        prov_id = provider.strip().lower() if provider else None
        req_ts = request_timestamp or datetime.now(UTC)
        attempts = [(cand, prov_id) for cand in candidates]
        if prov_id is not None:
            attempts += [(cand, None) for cand in candidates]
        for cand, attempt_provider in attempts:
            try:
                p = genai_prices.calc_price(
                    usage, cand, provider_id=attempt_provider, genai_request_timestamp=req_ts
                )
            except _GENAI_PRICES_UNPRICED_ERRORS:
                continue
            return RequestCost(round(float(p.total_price), 6), f"genai_prices:{p.provider.id}")
        return None

    def calculate_request_cost(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        server: str | None = None,
        provider: str | None = None,
        request_timestamp: datetime | None = None,
        served_by: str | None = None,
        served_model: str | None = None,
        cache_read_tokens: int = 0,
        cache_write_tokens: int = 0,
    ) -> RequestCost:
        """The cost of a request at its real token usage and timestamp, and its pricing source.

        A local call costs nothing, whatever override names its model or server (#1631). A
        hosted model that neither an override nor genai-prices prices costs $0 with the source
        `unknown`, and the registry logs one warning for each such model (#1672).

        `cache_read_tokens` is the part of `prompt_tokens` that the provider read from its cache.
        It costs the cached input rate of the price, or the prompt rate when the price has none
        (#4403). `cache_write_tokens` is the part of `prompt_tokens` that the provider wrote to its
        cache. A genai-prices price costs it at the cache write rate of the model. A price override
        has no cache write rate, so it costs these tokens at the prompt rate (#3658).

        `served_model` is the deployment model that a gateway reply names, a LiteLLM model
        reference such as `openai/gpt-4o`. When the reply names it, a hosted call is priced at
        it and not at `model`, the route name that the client asked for, which genai-prices does
        not know. genai-prices takes the provider from the prefix of the reference (#2031).
        """
        if is_local(
            server=server,
            provider=provider,
            served_by=served_by,
            served_model=served_model,
            model=model,
        ):
            return RequestCost(0.0, CONST_PRICING_SOURCE_LOCAL)
        if served_model:
            model, provider = served_model, CONST_GENAI_PRICES_LITELLM_PROVIDER

        override = self._get_override_pricing(model, server)
        if override is not None:
            return RequestCost(
                override.calculate_cost(prompt_tokens, completion_tokens, cache_read_tokens),
                override.source,
            )

        priced = self._genai_prices_cost(
            model,
            prompt_tokens,
            completion_tokens,
            provider,
            request_timestamp,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
        )
        if priced is not None:
            return priced

        provider_name = provider.strip().lower() if provider else ""
        self._warn_unpriced_once(
            ("hosted", provider_name, model.strip().lower()),
            MESSAGES.ai.hosted_model_unpriced.format(
                model=model, provider=provider_name or "(none)"
            ),
        )
        return RequestCost(0.0, CONST_PRICING_SOURCE_UNKNOWN)

    def set_custom_pricing(
        self, target: str, prompt_rate: float, completion_rate: float
    ) -> ModelPricing:
        """Store custom pricing override for a model or server endpoint."""
        pricing = ModelPricing(
            prompt_usd_per_million=float(prompt_rate),
            completion_usd_per_million=float(completion_rate),
            source="custom_override",
            updated_at=datetime.now(UTC).isoformat(),
        )
        self._overrides[target.strip().lower()] = pricing
        self._save_overrides()
        self._pricing_cache.clear()
        return pricing

    def _save_overrides(self) -> None:
        """Persist custom pricing overrides to disk."""
        self.ai_dir.mkdir(parents=True, exist_ok=True)
        data = {k: v.model_dump() for k, v in self._overrides.items()}
        self.overrides_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _build_catalog(self) -> dict[str, ModelPricing]:
        """Extract baseline pricing catalog from genai-prices snapshot."""
        import genai_prices

        catalog: dict[str, ModelPricing] = {}
        usage = genai_prices.Usage(input_tokens=1_000, output_tokens=1_000)
        ds = genai_prices.data_snapshot.get_snapshot()
        for prov in ds.providers:
            for m in prov.models:
                m_key = m.id.lower()
                if m_key in catalog:
                    continue
                try:
                    p = genai_prices.calc_price(usage, m.id, provider_id=prov.id)
                    catalog[m_key] = ModelPricing(
                        prompt_usd_per_million=round(float(p.input_price) * 1_000.0, 6),
                        completion_usd_per_million=round(float(p.output_price) * 1_000.0, 6),
                        source=f"genai_prices:{prov.id}",
                    )
                except Exception:  # noqa: BLE001, S112
                    continue
        return catalog

    def list_all_pricing(self) -> dict[str, ModelPricing]:
        """Return merged pricing dictionary: genai-prices models and custom overrides."""
        if not self._catalog:
            self._catalog = self._build_catalog()
        merged = dict(self._catalog)
        merged.update(_HOSTED_GROUP_PRICES)
        merged.update(self._configured_overrides)
        merged.update(self._overrides)
        return merged

    @staticmethod
    def _fetch_raw_pricing_payload(source_url: str | None, timeout: float) -> object:
        """Fetch raw JSON pricing payload from local file, custom URL, or default registry.

        A custom URL is fetched at the configured level: loopback, or private when
        `ai.allow_private_network` is set. The default registry of genai-prices is a public
        API, fetched at the public level. The connect checks each address.
        """
        from devops_cli.http.egress import EgressLevel, configured_level

        if source_url and Path(source_url).is_file():
            raw = json.loads(Path(source_url).read_text(encoding="utf-8"))
        elif source_url:
            raw = _fetch_pricing_json(source_url, configured_level(), timeout)
        else:
            import genai_prices

            raw = _fetch_pricing_json(genai_prices.UpdatePrices().url, EgressLevel.PUBLIC, timeout)
        if isinstance(raw, dict) and "providers" in raw:
            return raw["providers"]
        return raw

    def update_from_remote(
        self, source_url: str | None = None, timeout: float = 15.0
    ) -> UpdatePricingResult:
        """Synchronize model pricing catalog from remote genai-prices registry or file."""
        from genai_prices.data_snapshot import (
            DataSnapshot,
            _bundled_snapshot,
            set_custom_snapshot,
        )
        from genai_prices.types import _providers_from_raw

        fetched = self._fetch_raw_pricing_payload(source_url, timeout)
        if not isinstance(fetched, list):
            raise ValidationError("Expected fetched prices payload to be a provider array")

        fetched_at = datetime.now(tz=UTC)
        bundled = _bundled_snapshot()
        preprocessed = _preprocess_raw_providers(fetched, bundled.providers)
        source_providers = _providers_from_raw(preprocessed)
        merged_providers = _merge_providers(source_providers, bundled.providers)

        snapshot = DataSnapshot(
            providers=merged_providers, from_auto_update=True, timestamp=fetched_at
        )
        set_custom_snapshot(snapshot)

        self.ai_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "genai_prices_version": _get_installed_genai_prices_version(),
            "fetched_at": fetched_at.isoformat(),
            "providers": fetched,
        }
        self.snapshot_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        self._pricing_cache.clear()
        self._catalog.clear()

        source_count = sum(len(p.models) for p in source_providers)
        merged_count = sum(len(p.models) for p in merged_providers)
        return UpdatePricingResult(source_model_count=source_count, merged_model_count=merged_count)

    def reset_pricing(self) -> None:
        """Reset custom pricing snapshot, removing persisted file and restoring bundled catalog."""
        from genai_prices.data_snapshot import set_custom_snapshot

        if self.snapshot_path.is_file():
            try:
                self.snapshot_path.unlink()
            except OSError:
                pass
        set_custom_snapshot(None)
        self._pricing_cache.clear()
        self._catalog.clear()


_GLOBAL_REGISTRY: PricingRegistry | None = None


def _fetch_pricing_json(url: str, level: EgressLevel, timeout: float) -> object:
    """GET `url` with a client of the HTTP entry point at `level`, and parse the JSON reply.

    `timeout` bounds each phase of the request, the connect included.
    """
    import httpx2

    from devops_cli.http.entry import http_client

    with http_client(level, timeout=httpx2.Timeout(timeout)) as client:
        response = client.get(url)
        response.raise_for_status()
    return json.loads(response.content)


def get_pricing_registry(data_dir: Path | None = None) -> PricingRegistry:
    """Return singleton PricingRegistry instance."""
    global _GLOBAL_REGISTRY
    if _GLOBAL_REGISTRY is None or data_dir is not None:
        _GLOBAL_REGISTRY = PricingRegistry(data_dir=data_dir)
    return _GLOBAL_REGISTRY


def reset_pricing_registry() -> None:
    """Drop the global PricingRegistry singleton."""
    global _GLOBAL_REGISTRY
    _GLOBAL_REGISTRY = None
