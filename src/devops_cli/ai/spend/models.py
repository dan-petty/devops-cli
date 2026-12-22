"""Data models for AI/LLM request spend tracking and pricing registry."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from pydantic_ai.messages import FinishReason
else:
    FinishReason = Literal["stop", "length", "content_filter", "tool_call", "error"]


class ModelPricing(BaseModel):
    """Token pricing in USD per 1,000,000 tokens."""

    model_config = ConfigDict(extra="ignore")

    prompt_usd_per_million: float = 0.0
    completion_usd_per_million: float = 0.0
    # The price of a prompt token that the provider reads from its cache. None when the price
    # names no such rate: then a cached prompt token costs the prompt price (#4403).
    cache_read_usd_per_million: float | None = None
    # True when the rates are set as a ceiling for the endpoints that serve the route: a billed cost
    # below the configured cost is expected, and only a billed cost above it is a defect. False for
    # a price that records the rates of one source. `reconcile-openrouter` gives such a price a
    # one-sided band (#9244).
    upper_bound: bool = False
    source: str = "default"
    updated_at: str | None = None

    def calculate_cost(
        self, prompt_tokens: int, completion_tokens: int, cache_read_tokens: int = 0
    ) -> float:
        """Calculate total USD cost for the given token counts.

        `cache_read_tokens` is the part of `prompt_tokens` that the provider read from its cache,
        as the OpenAI usage (`prompt_tokens_details.cached_tokens`), pydantic-ai and genai-prices
        count it.
        """
        cache_rate = (
            self.prompt_usd_per_million
            if self.cache_read_usd_per_million is None
            else self.cache_read_usd_per_million
        )
        new_prompt_cost = (
            (prompt_tokens - cache_read_tokens) / 1_000_000.0
        ) * self.prompt_usd_per_million
        cached_prompt_cost = (cache_read_tokens / 1_000_000.0) * cache_rate
        completion_cost = (completion_tokens / 1_000_000.0) * self.completion_usd_per_million
        return round(new_prompt_cost + cached_prompt_cost + completion_cost, 6)


class SpendRecord(BaseModel):
    """Single AI request spend and usage ledger record."""

    model_config = ConfigDict(extra="ignore")

    id: int | None = None
    timestamp: str
    provider: str
    server: str
    backend_info: str | None = None
    # The backend that served the call: host label of `served_by`, else LiteLLM provider prefix of
    # `served_model`, else empty (#5546).
    backend: str = ""
    # The backend a gateway routed the call to (its api_base); None without a gateway.
    served_by: str | None = None
    # The model the client asked for, such as a gateway route name.
    model: str
    # The deployment model a gateway named as the model that served the call, which priced it;
    # None when no gateway named one (#2031).
    served_model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    # The parts of `prompt_tokens` that the provider read from its cache and wrote to it (#3658).
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0
    cached: bool = False
    call_path: str = ""
    request_type: str = "chat"
    duration_seconds: float = 0.0
    stage: str | None = None
    # Why the provider says the reply ended; None when it did not say.
    finish_reason: FinishReason | None = None
    # Where the price came from: `local`, `unknown`, the source of a price override or
    # `genai_prices:<provider>`. None when the response cache answered and no model ran (#1672).
    pricing_source: str | None = None


class ServerSpendSummary(BaseModel):
    """Aggregated spend and token metrics for a single backend service/server."""

    model_config = ConfigDict(extra="ignore")

    server: str
    provider: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    # The input tokens of embedding requests, counted in `prompt_tokens` too (#1623).
    embedding_tokens: int = 0
    approx_spend_usd: float = 0.0
    models: list[str] = Field(default_factory=list)
    first_seen: str | None = None
    last_seen: str | None = None
    is_local: bool = False
    # The hosted cost of the tokens at the reference models; None when a reference model that
    # prices them has no price (#1672).
    cost_equivalent_usd: float | None = 0.0


class ModelSpendSummary(BaseModel):
    """Aggregated spend and token metrics for a specific model."""

    model_config = ConfigDict(extra="ignore")

    model: str
    provider: str
    request_count: int = 0
    # The requests the response cache answered, counted in `request_count` (#816).
    cached_requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    cache_read_tokens: int = 0
    # The input tokens of embedding requests, counted in `prompt_tokens` too (#1623).
    embedding_tokens: int = 0
    approx_spend_usd: float = 0.0
    prompt_usd_per_million: float = 0.0
    completion_usd_per_million: float = 0.0
    # None when a reference model that prices the tokens has no price (#1672).
    cost_equivalent_usd: float | None = 0.0


class ProviderSpendSummary(BaseModel):
    """Aggregated spend and token metrics for a provider category."""

    model_config = ConfigDict(extra="ignore")

    provider: str
    request_count: int = 0
    total_tokens: int = 0
    approx_spend_usd: float = 0.0
    server_count: int = 1


class BackendSpendSummary(BaseModel):
    """Usage of one backend that a gateway routed calls to."""

    served_by: str
    models: list[str] = Field(default_factory=list)
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    completion_tokens_per_request: float = 0.0
    mean_duration_seconds: float = 0.0


class StageSpendSummary(BaseModel):
    """Aggregated spend and token metrics for an execution stage or task."""

    model_config = ConfigDict(extra="ignore")

    stage: str
    request_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    # The input tokens of embedding requests, counted in `prompt_tokens` too (#1623).
    embedding_tokens: int = 0
    approx_spend_usd: float = 0.0
    # None when a reference model that prices the tokens has no price (#1672).
    cost_equivalent_usd: float | None = 0.0


class LifetimeSpendReport(BaseModel):
    """Consolidated lifetime spend and usage report across all backends."""

    model_config = ConfigDict(extra="ignore")

    total_spend_usd: float = 0.0
    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    total_reasoning_tokens: int = 0
    # The input tokens of embedding requests, counted in `total_prompt_tokens` too (#1623).
    total_embedding_tokens: int = 0
    cached_requests: int = 0
    active_servers_count: int = 0
    active_models_count: int = 0
    first_recorded_at: str | None = None
    last_recorded_at: str | None = None
    servers: list[ServerSpendSummary] = Field(default_factory=list)
    models: list[ModelSpendSummary] = Field(default_factory=list)
    providers: list[ProviderSpendSummary] = Field(default_factory=list)
    backends: list[BackendSpendSummary] = Field(default_factory=list)
    stages: list[StageSpendSummary] = Field(default_factory=list)
    # The ledger sets both reference models from the settings, or `reference_model` from the
    # option that names it, when it builds the report (#2447).
    reference_model: str = ""
    # The model that prices embedding tokens, which `reference_model` does not (#1623).
    reference_embedding_model: str = ""
    # The reference models that neither genai-prices nor a price override prices (#1672).
    unpriced_reference_models: list[str] = Field(default_factory=list)
    local_requests: int = 0
    local_prompt_tokens: int = 0
    local_completion_tokens: int = 0
    local_tokens: int = 0
    # The input tokens of local embedding requests, counted in `local_prompt_tokens` too.
    local_embedding_tokens: int = 0
    # The three savings values are None when a reference model that prices the tokens has no
    # price, so a report never shows unpriced savings as $0 (#1672).
    local_cost_equivalent_usd: float | None = 0.0
    counterfactual_spend_usd: float | None = 0.0
    counterfactual_savings_usd: float | None = 0.0
    hardware_cost_usd: float = 0.0
    hardware_payoff: HardwarePayoffSummary | None = None


class HardwarePayoffSummary(BaseModel):
    """Hardware investment payoff and ROI tracking from local LLM inference savings."""

    model_config = ConfigDict(extra="ignore")

    hardware_cost_usd: float = 0.0
    cumulative_savings_usd: float = 0.0
    net_value_usd: float = 0.0
    payoff_percentage: float = 0.0
    is_paid_off: bool = False
    remaining_usd: float = 0.0
    daily_savings_usd: float = 0.0
    estimated_days_to_payoff: float | None = None
    reference_model: str


class PeriodSpendSummary(BaseModel):
    """Spend, token, and savings metrics for a single time period (day or week)."""

    model_config = ConfigDict(extra="ignore")

    period: str
    requests: int = 0
    local_tokens: int = 0
    actual_spend: float = 0.0
    actual_spend_usd: float = 0.0
    local_cost_equivalent: float | None = 0.0
    local_cost_equivalent_usd: float | None = 0.0
    cloud_spend_avoided: float | None = 0.0
    cloud_spend_avoided_usd: float | None = 0.0
