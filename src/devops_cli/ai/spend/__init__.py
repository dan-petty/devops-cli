"""AI/LLM request spend tracking and open-source pricing engine."""

from __future__ import annotations

from devops_cli.ai.spend.ledger import (
    SpendLedger,
    get_spend_ledger,
    model_answer_labels,
    track_request_spend,
)
from devops_cli.ai.spend.models import (
    HardwarePayoffSummary,
    LifetimeSpendReport,
    ModelPricing,
    ModelSpendSummary,
    PeriodSpendSummary,
    ProviderSpendSummary,
    ServerSpendSummary,
    SpendRecord,
    StageSpendSummary,
)
from devops_cli.ai.spend.openrouter_reconcile import (
    DEFAULT_OPENROUTER_TOLERANCE_PERCENT,
    OpenRouterReconcileResult,
    gateway_openrouter_spend,
    openrouter_activity_spend,
    reconcile_openrouter_spend,
)
from devops_cli.ai.spend.payoff import compute_hardware_payoff
from devops_cli.ai.spend.pricing import (
    PricingRegistry,
    UpdatePricingResult,
    get_pricing_registry,
    is_local,
)
from devops_cli.ai.spend.prometheus import export_ai_spend_prometheus
from devops_cli.ai.spend.stage import current_stage, resolve_spend_stage, stage_scope

__all__ = [
    "DEFAULT_OPENROUTER_TOLERANCE_PERCENT",
    "HardwarePayoffSummary",
    "LifetimeSpendReport",
    "ModelPricing",
    "ModelSpendSummary",
    "OpenRouterReconcileResult",
    "PeriodSpendSummary",
    "PricingRegistry",
    "ProviderSpendSummary",
    "ServerSpendSummary",
    "SpendLedger",
    "SpendRecord",
    "StageSpendSummary",
    "UpdatePricingResult",
    "compute_hardware_payoff",
    "current_stage",
    "export_ai_spend_prometheus",
    "gateway_openrouter_spend",
    "get_pricing_registry",
    "get_spend_ledger",
    "is_local",
    "model_answer_labels",
    "openrouter_activity_spend",
    "reconcile_openrouter_spend",
    "resolve_spend_stage",
    "stage_scope",
    "track_request_spend",
]
