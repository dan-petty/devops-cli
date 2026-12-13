"""Pydantic resource models for OpenTofu and Terraform operations."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class TFPlanRequest(BaseModel):
    """Request parameters for generating OpenTofu/Terraform infrastructure plans."""

    directory: str = Field(default="tf", description="Target IaC directory containing manifests")
    var_file: str | None = Field(default=None, description="Optional path to tfvars file")
    detailed_exitcode: bool = Field(
        default=False, description="Return detailed exit codes (0=clean, 1=error, 2=diff)"
    )


class TFPlanResult(BaseModel):
    """Results from OpenTofu/Terraform plan execution."""

    directory: str = Field(..., description="Target IaC directory")
    has_changes: bool = Field(default=False, description="Whether plan includes resource changes")
    resources_to_add: int = Field(default=0, description="Count of resources to create")
    resources_to_change: int = Field(default=0, description="Count of resources to modify in-place")
    resources_to_destroy: int = Field(default=0, description="Count of resources to destroy")
    plan_output: str = Field(default="", description="Formatted plan summary text")
    success: bool = Field(default=True, description="Whether plan generated successfully")


class TFApplyRequest(BaseModel):
    """Request parameters for applying OpenTofu/Terraform infrastructure changes."""

    directory: str = Field(default="tf", description="Target IaC directory")
    auto_approve: bool = Field(default=False, description="Skip interactive approval prompt")
    var_file: str | None = Field(default=None, description="Optional path to tfvars file")


class TFApplyResult(BaseModel):
    """Execution report from OpenTofu/Terraform apply."""

    directory: str = Field(..., description="Applied IaC directory")
    resources_added: int = Field(default=0, description="Count of resources created")
    resources_changed: int = Field(default=0, description="Count of resources updated")
    resources_destroyed: int = Field(default=0, description="Count of resources destroyed")
    outputs: dict[str, Any] = Field(
        default_factory=dict, description="Terraform outputs produced after apply"
    )
    success: bool = Field(default=True, description="Whether apply completed successfully")


class TFOutputRequest(BaseModel):
    """Request parameters for querying OpenTofu/Terraform outputs."""

    directory: str = Field(default="tf", description="Target IaC directory")
    output_name: str | None = Field(
        default=None, description="Specific output variable name (None for all)"
    )


class TFOutputResult(BaseModel):
    """Query results for OpenTofu/Terraform output variables."""

    directory: str = Field(..., description="Target IaC directory")
    outputs: dict[str, Any] = Field(
        default_factory=dict, description="Discovered output variable values"
    )
    success: bool = Field(default=True, description="Whether output query succeeded")
    dry_run: bool = Field(default=False, description="Whether query was executed under dry run")
    requests: list[dict[str, Any]] = Field(
        default_factory=list, description="Ordered planned requests in dry run"
    )


class TFLintRequest(BaseModel):
    """Request parameters for TFLint static provider and syntax checks."""

    directory: str = Field(default="tf", description="Target IaC directory")


class TFLintIssue(BaseModel):
    """Single lint issue reported by TFLint."""

    rule_name: str = Field(..., description="TFLint rule identifier")
    message: str = Field(..., description="Lint failure message")
    location: str = Field(..., description="File location in canonical file.ext:line format")
    severity: str = Field(default="WARNING", description="Issue severity")


class TFLintResult(BaseModel):
    """Execution report from TFLint static checks."""

    directory: str = Field(..., description="Target IaC directory")
    passed: bool = Field(default=True, description="Whether all static rules passed")
    issues_count: int = Field(default=0, description="Total count of lint issues found")
    issues: list[TFLintIssue] = Field(default_factory=list, description="Discovered lint issues")
    dry_run: bool = Field(default=False, description="Whether check was executed under dry run")
    requests: list[dict[str, Any]] = Field(
        default_factory=list, description="Ordered planned requests in dry run"
    )


class TFCostResource(BaseModel):
    """Single cloud infrastructure resource cost estimate."""

    name: str = Field(..., description="Resource name/identifier")
    resource_type: str = Field(
        default="", alias="resourceType", description="Terraform resource type"
    )
    hourly_cost: float = Field(default=0.0, alias="hourlyCost", description="Hourly cost estimate")
    monthly_cost: float = Field(
        default=0.0, alias="monthlyCost", description="Monthly cost estimate"
    )

    model_config = {"populate_by_name": True}


class TFCostBreakdownResult(BaseModel):
    """Execution report and cost breakdown from Infracost."""

    directory: str = Field(default="tf", description="Target IaC directory")
    currency: str = Field(default="USD", description="Billing currency")
    total_hourly_cost: float = Field(default=0.0, description="Total estimated hourly cost")
    total_monthly_cost: float = Field(default=0.0, description="Total estimated monthly cost")
    past_monthly_cost: float | None = Field(
        default=None, description="Previous baseline monthly cost"
    )
    diff_monthly_cost: float | None = Field(default=None, description="Delta monthly cost change")
    budget_exceeded: bool = Field(
        default=False, description="Whether budget threshold was exceeded"
    )
    resources: list[TFCostResource] = Field(
        default_factory=list, description="Resource cost line items"
    )
    source: str = Field(
        default="infracost", description="Execution engine source (infracost, mock)"
    )
    dry_run: bool = Field(
        default=False, description="Whether estimation was executed under dry run"
    )
    requests: list[dict[str, Any]] = Field(
        default_factory=list, description="Ordered planned requests in dry run"
    )
    raw_json: dict[str, Any] | None = Field(default=None, description="Raw JSON data payload")

    model_config = {"populate_by_name": True}


# =============================================================================
# OpenTofu State, Graph, Blast Radius, and Drift Models
# =============================================================================


class IaCStateResource(BaseModel):
    """A resource instance recorded in a Terraform/OpenTofu state file."""

    address: str = Field(..., description="Canonical state address")
    mode: str = Field(default="managed", description="State mode (managed or data)")
    resource_type: str = Field(default="", description="Provider resource type")
    name: str = Field(default="", description="Local resource name")
    provider: str = Field(default="", description="Fully qualified provider reference")
    module: str = Field(default="", description="Owning module path, empty for the root module")
    instance_count: int = Field(default=0, description="Number of recorded instances")


class IaCState(BaseModel):
    """Typed projection of a Terraform/OpenTofu state file."""

    version: int = Field(default=0, description="State format version")
    terraform_version: str = Field(default="", description="Binary version that wrote the state")
    serial: int = Field(default=0, description="State serial number")
    lineage: str = Field(default="", description="State lineage identifier")
    resources: list[IaCStateResource] = Field(
        default_factory=list, description="Recorded resource instances"
    )
    outputs: dict[str, Any] = Field(default_factory=dict, description="Recorded output values")


class IgnoredDrift(BaseModel):
    """A `resource_drift` entry that drift detection does not count. It holds the names of the
    changed attributes, never their values."""

    address: str = Field(..., description="Resource address of the entry")
    provider: str = Field(default="", description="Provider source of the entry")
    attributes: list[str] = Field(
        default_factory=list, description="Names of the changed top-level attributes"
    )
    reason: str = Field(default="", description="Why the entry does not count as drift")


class PlanDriftResult(BaseModel):
    """Results from `tofu plan -refresh-only` and saved-plan `checks` inspection."""

    drifted: list[str] = Field(
        default_factory=list,
        description="Resource addresses with live attribute drift",
    )
    changed_attributes: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Names of the changed top-level attributes of each drifted address, no values",
    )
    ignored: list[IgnoredDrift] = Field(
        default_factory=list,
        description="`resource_drift` entries that do not count as drift",
    )
    output_changes: list[str] = Field(
        default_factory=list,
        description="Root output names whose refresh-only change is not no-op",
    )
    failed_checks: list[str] = Field(
        default_factory=list,
        description="Check block addresses whose saved-plan status is fail or error",
    )
    unknown_checks: list[str] = Field(
        default_factory=list,
        description="Check block addresses whose saved-plan status is unknown",
    )
    plan_returncode: int = Field(
        default=0,
        description="Exit code returned by `tofu plan -refresh-only`",
    )
    plan_error: str = Field(
        default="",
        description="Error output captured when `tofu plan` fails outside exit codes 0 and 2",
    )


class IaCDriftReport(BaseModel):
    """Live infrastructure drift reported from OpenTofu state and refresh plan."""

    directory: str = Field(default="", description="Analyzed configuration directory")
    state_count: int = Field(default=0, description="Managed resources recorded in state")
    drifted: list[str] = Field(
        default_factory=list,
        description="Resources with attribute drift against live infrastructure",
    )
    changed_attributes: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Names of the changed top-level attributes of each drifted address, no values",
    )
    ignored: list[IgnoredDrift] = Field(
        default_factory=list,
        description="`resource_drift` entries that do not count as drift",
    )
    output_changes: list[str] = Field(
        default_factory=list,
        description="Root output names whose refresh-only change is not no-op",
    )
    failed_checks: list[str] = Field(
        default_factory=list,
        description="Check block addresses with fail or error status in the saved plan",
    )
    unknown_checks: list[str] = Field(
        default_factory=list,
        description="Check block addresses with unknown status in the saved plan",
    )
    in_sync: list[str] = Field(
        default_factory=list, description="Recorded resource addresses with no detected drift"
    )
    drift_detected: bool = Field(default=False, description="Whether any drift was found")
    state_present: bool = Field(default=False, description="Whether state was read")
    plan_error: str = Field(
        default="",
        description="Error output if the refresh-only drift plan failed",
    )
    state_error: str = Field(
        default="",
        description="Error output if `tofu show -json` failed to read the state",
    )


class IaCBlastRadius(BaseModel):
    """Transitive impact of changing a single resource address."""

    address: str = Field(..., description="Resource address the analysis originates from")
    direct_dependents: list[str] = Field(
        default_factory=list, description="Addresses directly referencing this resource"
    )
    transitive_dependents: list[str] = Field(
        default_factory=list, description="All addresses transitively impacted"
    )
    depends_on: list[str] = Field(
        default_factory=list, description="Addresses this resource itself depends upon"
    )
    impact_count: int = Field(default=0, description="Total transitively impacted addresses")
