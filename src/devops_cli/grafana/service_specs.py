"""The specs of the service dashboards (`[[service]]` tables), with no Grafana SDK (#7212).

`grafana/service_dashboard.py` builds the dashboard JSON with `grafana-foundation-sdk`, which is a
dev-only package. The commands that only read the specs, such as the service catalog, import this
module.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from importlib import resources
from pathlib import Path
from string import Template
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

from devops_cli.exceptions import ConfigurationError
from devops_cli.exceptions.validation import ValidationError
from devops_cli.prometheus.slo_specs import SLO_WINDOW_DAYS, load_slo_spec

type Resource = Literal["memory", "cpu"]
type WorkloadKind = Literal["Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob", "Cluster"]
type LatencyUnit = Literal["s", "ms", "us"]
type ProfileType = Literal[
    "process_cpu:cpu:nanoseconds:cpu:nanoseconds", "memory:inuse_space:bytes:space:bytes"
]

# The file of the specs.
SPEC_FILE_NAME: Final = "services.toml"
# The Sloth specs of the product, as a table names them, and the copy of them in the package.
_PRODUCT_SLOS: Final = Path("k8s/devops/monitoring/slos")
_PACKAGED_SLOS: Final = "data/slos"
_PERCENT: Final = Decimal(100)
# The Grafana variables that a selector of a spec can name.
_VARIABLES: Final[frozenset[str]] = frozenset({"namespace", "workload"})
# One label matcher inside the braces of a PromQL selector, and the comma after it.
_MATCHER: Final = re.compile(
    r"""\s*(?P<matcher>(?P<label>[a-zA-Z_]\w*)\s*(?:=~|!~|!=|=)\s*"(?:[^"\\]|\\.)*")\s*(?:,|$)"""
)


@dataclass(frozen=True)
class Matcher:
    """One label matcher of a selector: its label, its text, and whether it names a variable."""

    label: str
    text: str

    @property
    def variable(self) -> bool:
        return not _VARIABLES.isdisjoint(Template(self.text).get_identifiers())


def label_matchers(text: str) -> list[Matcher]:
    """The label matchers of `text`, the inside of the braces of a selector. Raises ValueError for
    a text that holds anything else, so that no matcher is lost."""
    found: list[Matcher] = []
    position = 0
    while position < len(text):
        match = _MATCHER.match(text, position)
        if match is None:
            raise ValidationError(f"cannot read the matchers {text!r}")
        found.append(Matcher(match["label"], match["matcher"]))
        position = match.end()
    return found


def _product_slo_dir() -> Path:
    """The folder of the Sloth specs that the running release ships: the copy in the package, else
    the folder of the checkout that an editable install runs from."""
    packaged = Path(str(resources.files("devops_cli").joinpath(_PACKAGED_SLOS)))
    return packaged if packaged.is_dir() else Path(__file__).parents[3] / _PRODUCT_SLOS


def _resolve_sloth_path(sloth_path: Path, info: ValidationInfo) -> Path:
    """Resolve `sloth_path` relative to `spec_dir` context when present, else as given, else as a
    spec of the product that the running release ships (#10399)."""
    if not sloth_path.is_absolute() and isinstance(info.context, Mapping):
        spec_dir = info.context.get("spec_dir")
        if isinstance(spec_dir, Path):
            candidate = spec_dir / sloth_path
            if candidate.is_file():
                return candidate
    if sloth_path.is_file():
        return sloth_path
    if sloth_path.is_relative_to(_PRODUCT_SLOS):
        shipped = _product_slo_dir() / sloth_path.relative_to(_PRODUCT_SLOS)
        if shipped.is_file():
            return shipped
    raise ValidationError(f"sloth_spec file not found: {sloth_path}")


class ServiceSpec(BaseModel):
    """The spec of the dashboard of one Kubernetes service: its identity, its request metrics
    and its SLO. Each selector can name the Grafana variables `$namespace` and `$workload`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uid: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    title: str
    description: str
    namespace: str
    workload: str
    # The kind of the workload, which gives the names of its pods (#10393).
    kind: WorkloadKind = "Deployment"
    # A pattern of the pod names in place of the pattern of `kind`, for pods that no kind names,
    # such as the pods of runner Jobs (#10458). It can name `$workload`. It goes into a PromQL
    # string, so it holds no quote, no backslash and no newline.
    pods: str | None = Field(default=None, pattern=r'^[^"\\\n]+$')
    # The service of `catalog.toml` that owns a workload that an operator makes. No render holds
    # such a workload, so the catalog cannot find its service (#10402).
    catalog_service: str | None = Field(default=None, min_length=1)
    variables: bool = False
    # The base URL of the roadmap API (`https://example.com`, no path). With it, the job column of
    # the Service jobs table also links to the run record of the Job (#7272). Without it, the
    # table has no run link, so it shows no dead link.
    roadmap_api_url: str | None = Field(default=None, pattern=r"^https://[^\s\"\\?#]+[^/\s\"\\?#]$")
    # The repository of the folder `dan-petty/<repo>` that holds the dashboard. With it, the tags
    # start with the repository and the dashboard links to the others of the folder by that tag
    # (docs/DESIGN.md, "Dashboard folder"). Without it, the dashboard has neither (#9524).
    repo: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9.-]{0,99}$")
    # The counter of the requests of the service, with the matchers that select the service. It
    # ends with its matchers in braces, because `errors` goes into them. By default, a Gateway of
    # agentgateway serves the service, and the Kubernetes Service has the name of the workload.
    requests: str = Field(
        default=(
            'agentgateway_requests_total{backend=~"$workload.$namespace.svc.cluster.local:[0-9]+"}'
        ),
        pattern=r"\}$",
    )
    # The matcher, added to `requests`, that selects the failed requests.
    errors: str = 'status=~"5.."'
    # Optional PromQL expressions for services that no Gateway serves (#5475): when both are set,
    # the error ratio is `1 - good_events / valid_events`.
    good_events: str | None = Field(default=None, min_length=1)
    valid_events: str | None = Field(default=None, min_length=1)
    # Optional Sloth `prometheus/v1` YAML path supplying `slo_target` and `slo_window_days` (#5475).
    sloth_spec: Path | None = None
    # The histogram buckets of the latency, of the successful requests unless `latency_holds_failed`.
    latency: str = (
        "agentgateway_request_duration_seconds_bucket"
        '{backend=~"$workload.$namespace.svc.cluster.local:[0-9]+", status!~"5.."}'
    )
    # Leave out the Latency panel and its latency queries when a workload has no latency histogram (#8873).
    latency_panel: bool = True
    # Show the mean of the histogram of `latency` in place of its quantiles, for a histogram whose
    # series leave out their empty buckets: a sum of such buckets gives a false quantile (#10457).
    latency_mean: bool = False
    # `latency` holds failed requests too, so the panel does not say "successful" (#10500).
    latency_holds_failed: bool = False
    # The unit of the buckets of `latency`. The panel shows seconds (#10397).
    latency_unit: LatencyUnit = "s"
    slo_target: Decimal = Field(default=Decimal("0.999"), gt=0, lt=1)
    slo_window_days: int = Field(default=SLO_WINDOW_DAYS, gt=0)
    burn_rate_alerts: bool = False
    runbook_url: str = ""
    saturation: tuple[Resource, ...] = Field(default=("memory", "cpu"), min_length=1, max_length=2)
    logs: bool = True
    # The row Service jobs: the table of the Jobs of the Roadmap Service with their branch,
    # clone and state, and the Work log of the selected Job (#4621).
    jobs: bool = False
    profiles: tuple[ProfileType, ...] = ()

    @model_validator(mode="after")
    def _validate_sli_and_sloth(self, info: ValidationInfo) -> Self:
        """Validate `good_events`/`valid_events` pairing and load SLO settings from `sloth_spec`."""
        if (self.good_events is None) != (self.valid_events is None):
            raise ValueError("good_events and valid_events must both be set together")
        if self.sloth_spec is not None:
            conflicts = sorted(self.model_fields_set & {"slo_target", "slo_window_days"})
            if conflicts:
                joined = ", ".join(conflicts)
                raise ValueError(
                    f"sloth_spec cannot be set alongside {joined}; "
                    "the Sloth spec supplies the SLO objective and window"
                )
            resolved = _resolve_sloth_path(self.sloth_spec, info)
            try:
                slo = load_slo_spec(resolved)
            except ConfigurationError as error:
                raise ValueError(str(error)) from error
            objective_ratio = slo.objective / _PERCENT
            if not (Decimal(0) < objective_ratio < Decimal(1)):
                raise ValueError(
                    f"{resolved}: Sloth objective {slo.objective} produces ratio "
                    f"{objective_ratio} outside (0, 1)"
                )
            object.__setattr__(self, "slo_target", objective_ratio)
            object.__setattr__(self, "slo_window_days", SLO_WINDOW_DAYS)
        return self

    @model_validator(mode="after")
    def _validate_mean_latency(self) -> Self:
        """Refuse a `latency_mean` whose `latency` names no histogram: the mean reads the `_sum`
        and the `_count` of the histogram of its `_bucket` series."""
        if self.latency_mean and not self.latency.partition("{")[0].endswith("_bucket"):
            raise ValueError("latency_mean needs a `latency` that names a `_bucket` series")
        return self

    @model_validator(mode="after")
    def _validate_variables(self) -> Self:
        """Refuse a spec with `variables` whose requests the recording rules cannot sum, or
        incompatible `burn_rate_alerts` settings."""
        if self.burn_rate_alerts:
            if self.variables:
                raise ValueError("burn_rate_alerts cannot be set alongside variables")
            if self.slo_window_days != SLO_WINDOW_DAYS:
                raise ValueError(f"burn_rate_alerts requires slo_window_days={SLO_WINDOW_DAYS}")
        if not self.variables:
            return self
        if self.pods is not None:
            raise ValueError(
                "a spec with `variables` takes no `pods`: the queries read the pods of the "
                "selected Deployment"
            )
        if self.kind != "Deployment":
            raise ValueError(
                "a spec with `variables` takes no `kind`: the variables list Deployments"
            )
        if self.good_events is not None:
            raise ValueError(
                "a spec with `variables` takes `requests` and `errors`: the template cannot sum "
                "`good_events` and `valid_events` by label"
            )
        self.selectors()
        return self

    def selectors(self) -> dict[str, tuple[str, list[Matcher]]]:
        """The metric and the matchers of the requests and of the failed requests."""
        metric, _, inside = self.requests.partition("{")
        requests = label_matchers(inside.removesuffix("}"))
        return {
            "requests": (metric, requests),
            "failed_requests": (metric, [*requests, *label_matchers(self.errors)]),
        }

    @property
    def budget(self) -> Decimal:
        """The error budget: the share of the requests that can fail."""
        return 1 - self.slo_target

    @property
    def window(self) -> str:
        """The SLO window as a PromQL duration."""
        return f"{self.slo_window_days}d"


def load_specs(spec_file: Path) -> list[ServiceSpec]:
    """The specs of the `[[service]]` tables of `spec_file`."""
    document = tomllib.loads(spec_file.read_text(encoding="utf-8"))
    return [
        ServiceSpec.model_validate(entry, context={"spec_dir": spec_file.parent})
        for entry in document["service"]
    ]
