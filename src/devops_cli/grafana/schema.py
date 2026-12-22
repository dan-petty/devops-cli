"""Typed Grafana dashboard schema models.

Dashboards were maintained as large static JSON files in which every panel repeated its
datasource binding, colour mode, legend options, and grid position. That boilerplate is
tedious to diff, impossible to parameterise across clusters, and offers no way to catch a
malformed query or an overlapping layout before Grafana renders it.

These models describe the Grafana 10+ dashboard JSON shape, so a dashboard can be built
in Python, type-checked, linted, and serialised to exactly the JSON Grafana expects.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import (
    CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE,
    CONST_GRAFANA_SCHEMA_VERSION,
    CONST_GRAFANA_UPSTREAM_TAG,
)


class Datasource(BaseModel):
    """A datasource reference attached to a dashboard, panel, or target."""

    type: str = Field(default=CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE)
    uid: str = Field(default=CONST_GRAFANA_DEFAULT_DATASOURCE_TYPE)


class GridPos(BaseModel):
    """A panel's position and size on the 24-column dashboard grid."""

    h: int = Field(default=8, description="Height in grid rows")
    w: int = Field(default=12, description="Width in grid columns")
    x: int = Field(default=0, description="Left offset in grid columns")
    y: int = Field(default=0, description="Top offset in grid rows")

    @property
    def right(self) -> int:
        """Column immediately past the panel's right edge."""
        return self.x + self.w

    @property
    def bottom(self) -> int:
        """Row immediately past the panel's bottom edge."""
        return self.y + self.h

    def overlaps(self, other: GridPos) -> bool:
        """Report whether two panels occupy any of the same grid cells."""
        return (
            self.x < other.right
            and other.x < self.right
            and self.y < other.bottom
            and other.y < self.bottom
        )


class Target(BaseModel):
    """A single query backing a panel."""

    model_config = ConfigDict(populate_by_name=True)

    expr: str = Field(default="", description="PromQL expression")
    expression: str | None = Field(
        default=None,
        description="Server-side expression of a target of the Grafana expression datasource",
    )
    query_type: str | None = Field(
        default=None,
        alias="queryType",
        description="Query operation for plugin datasources such as grafana-github-datasource",
    )
    options: dict[str, Any] = Field(default_factory=dict)
    legend_format: str = Field(default="", alias="legendFormat")
    ref_id: str = Field(
        default="",
        alias="refId",
        description="The refId that the target states; empty when it states none, and Grafana "
        "then gives it the next free id when it loads the panel (linter.grafana_ref_ids)",
    )
    datasource: Datasource = Field(default_factory=Datasource)
    hide: bool = Field(default=False, description="Grafana runs the query and draws no series")
    instant: bool = False
    label_selector: str | None = Field(default=None, alias="labelSelector")
    profile_type_id: str | None = Field(default=None, alias="profileTypeId")
    url: str | None = Field(
        default=None, description="Relative or full URL for Infinity datasource"
    )
    root_selector: str | None = Field(
        default=None, description="JSON root selector for Infinity datasource"
    )


class Legend(BaseModel):
    """Panel legend rendering options."""

    model_config = ConfigDict(populate_by_name=True)

    display_mode: str = Field(default="list", alias="displayMode")
    placement: str = Field(default="bottom")


class FieldDefaults(BaseModel):
    """Default field configuration shared by a panel's series."""

    model_config = ConfigDict(populate_by_name=True)

    color: dict[str, Any] = Field(default_factory=lambda: {"mode": "fixed", "fixedColor": "text"})
    custom: dict[str, Any] = Field(default_factory=dict)
    mappings: list[dict[str, Any]] = Field(default_factory=list)
    thresholds: dict[str, Any] | None = Field(default=None)
    unit: str | None = Field(default=None)
    no_value: str | None = Field(default=None, alias="noValue")


class FieldConfig(BaseModel):
    """Field configuration block, mirroring the Grafana panel schema."""

    defaults: FieldDefaults = Field(default_factory=FieldDefaults)
    overrides: list[dict[str, Any]] = Field(default_factory=list)


class Panel(BaseModel):
    """A dashboard panel."""

    model_config = ConfigDict(populate_by_name=True)

    id: int = Field(default=0)
    title: str = Field(default="")
    type: str = Field(default="timeseries")
    grid_pos: GridPos = Field(default_factory=GridPos, alias="gridPos")
    targets: list[Target] = Field(default_factory=list)
    datasource: Datasource | None = Field(default=None)
    field_config: FieldConfig | None = Field(default=None, alias="fieldConfig")
    options: dict[str, Any] = Field(default_factory=dict)
    time_from: str | None = Field(default=None, alias="timeFrom")
    collapsed: bool | None = Field(default=None)
    description: str | None = Field(default=None)
    panels: list[Panel] = Field(default_factory=list)

    @property
    def is_row(self) -> bool:
        """Report whether the panel is a layout row rather than a visualisation."""
        return self.type == "row"


class Dashboard(BaseModel):
    """A complete Grafana dashboard."""

    model_config = ConfigDict(populate_by_name=True)

    uid: str = Field(default="")
    title: str = Field(default="")
    description: str = Field(default="")
    tags: list[str] = Field(default_factory=list)
    timezone: str = Field(default="browser")
    editable: bool = Field(default=True)
    refresh: str = Field(default="30s")
    schema_version: int = Field(default=CONST_GRAFANA_SCHEMA_VERSION, alias="schemaVersion")
    version: int = Field(default=1)
    panels: list[Panel] = Field(default_factory=list)
    templating: dict[str, Any] = Field(default_factory=dict)
    time: dict[str, str] = Field(default_factory=lambda: {"from": "now-6h", "to": "now"})
    annotations: dict[str, Any] = Field(default_factory=dict)
    links: list[dict[str, Any]] = Field(default_factory=list)
    gnet_id: int | None = Field(default=None, alias="gnetId")

    @property
    def is_upstream_copy(self) -> bool:
        """Whether the dashboard is a copy of an upstream one: a grafana.com id or the tag."""
        return self.gnet_id is not None or CONST_GRAFANA_UPSTREAM_TAG in self.tags


__all__ = [
    "Dashboard",
    "Datasource",
    "FieldConfig",
    "FieldDefaults",
    "GridPos",
    "Legend",
    "Panel",
    "Target",
]
