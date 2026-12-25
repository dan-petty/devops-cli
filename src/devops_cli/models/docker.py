"""Pydantic resource models for Docker operations and CLI functions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import CONST_MAX_ERROR_DETAIL_LENGTH


class DockerPruneRequest(BaseModel):
    """Request parameters for Docker cleanup and prune operations."""

    all_resources: bool = Field(
        default=False, description="Remove all unused images, not just dangling ones"
    )
    volumes: bool = Field(default=False, description="Prune unused Docker volumes")
    dry_run: bool = Field(
        default=False, description="Simulate pruning without removing containers or images"
    )


class DockerPruneResult(BaseModel):
    """Execution result for Docker prune operations."""

    containers_deleted: int = Field(default=0, description="Number of containers removed")
    images_deleted: int = Field(default=0, description="Number of images removed")
    volumes_deleted: int = Field(default=0, description="Number of volumes removed")
    space_reclaimed_bytes: int = Field(
        default=0, description="Total storage space reclaimed in bytes"
    )
    space_reclaimed_human: str = Field(
        default="0B", description="Human-readable storage space reclaimed"
    )
    success: bool = Field(default=True, description="Whether the prune operation completed cleanly")
    details: list[str] = Field(
        default_factory=list, description="Detailed log records from docker prune"
    )


class ContainerStatEntry(BaseModel):
    """Real-time performance and resource utilization metrics for a container."""

    container_id: str = Field(..., description="Container ID or truncated hash")
    name: str = Field(..., description="Container name")
    cpu_percentage: float = Field(default=0.0, description="CPU utilization percentage")
    memory_usage_bytes: int = Field(default=0, description="Memory used in bytes")
    memory_limit_bytes: int = Field(default=0, description="Memory limit in bytes")
    memory_percentage: float = Field(default=0.0, description="Memory utilization percentage")
    net_io_in_bytes: int = Field(default=0, description="Network ingress bytes")
    net_io_out_bytes: int = Field(default=0, description="Network egress bytes")
    block_io_read_bytes: int = Field(default=0, description="Block storage read bytes")
    block_io_write_bytes: int = Field(default=0, description="Block storage write bytes")
    pids_count: int = Field(default=0, description="Active PID count")


class DockerStatsRequest(BaseModel):
    """Request parameters for Docker container statistics."""

    all_containers: bool = Field(
        default=False, description="Include stopped containers in statistics query"
    )
    no_stream: bool = Field(default=True, description="Capture single snapshot without streaming")


class DockerStatsResult(BaseModel):
    """Aggregated statistics snapshot for Docker containers."""

    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="Snapshot capture timestamp"
    )
    containers: list[ContainerStatEntry] = Field(
        default_factory=list, description="Container statistics entries"
    )
    total_containers: int = Field(default=0, description="Total number of running containers")


class ContainerState(BaseModel):
    """Typed container state projected from the Docker Engine API inspect payload.

    Replaces unstructured `docker inspect` stdout scraping with a strongly typed
    projection so callers never parse Go template output or raw JSON dictionaries.
    """

    container_id: str = Field(..., description="Full container ID hash")
    name: str = Field(default="", description="Container name without leading slash")
    image: str = Field(default="", description="Image reference the container was created from")
    status: str = Field(default="", description="Engine lifecycle state (running, exited, ...)")
    running: bool = Field(default=False, description="Whether the container is currently running")
    exit_code: int | None = Field(default=None, description="Exit status code once terminated")
    health: str | None = Field(default=None, description="Healthcheck status when configured")
    created_at: str = Field(default="", description="RFC 3339 container creation timestamp")
    started_at: str | None = Field(default=None, description="RFC 3339 container start timestamp")
    network_mode: str = Field(default="", description="Effective container network mode")
    labels: dict[str, str] = Field(default_factory=dict, description="Container metadata labels")
    ports: dict[str, list[dict[str, str]]] = Field(
        default_factory=dict, description="Published port bindings keyed by container port"
    )


class BuildCacheRecord(BaseModel):
    """A single BuildKit build-cache record reported by the Engine disk-usage endpoint."""

    cache_id: str = Field(..., description="BuildKit cache record ID")
    parent: str | None = Field(default=None, description="Parent cache record ID")
    cache_type: str = Field(default="", description="BuildKit solver vertex class")
    description: str = Field(default="", description="Human-readable build step description")
    in_use: bool = Field(default=False, description="Whether the record backs a live build")
    shared: bool = Field(default=False, description="Whether the record is shared across builds")
    size_bytes: int = Field(default=0, description="On-disk size of the cache record in bytes")
    usage_count: int = Field(default=0, description="Number of builds that reused this record")
    created_at: str = Field(default="", description="RFC 3339 cache record creation timestamp")
    last_used_at: str | None = Field(default=None, description="RFC 3339 last reuse timestamp")


class BuildCacheReport(BaseModel):
    """Aggregated BuildKit multi-stage layer cache introspection report."""

    records: list[BuildCacheRecord] = Field(
        default_factory=list, description="Individual build-cache records"
    )
    total_bytes: int = Field(default=0, description="Total size of all build-cache records")
    reclaimable_bytes: int = Field(
        default=0, description="Size of cache records not currently in use"
    )
    in_use_count: int = Field(default=0, description="Number of records backing live builds")
    shared_count: int = Field(default=0, description="Number of records shared across builds")
    reuse_ratio: float = Field(
        default=0.0, description="Fraction of cache bytes reused by at least one build (0.0 - 1.0)"
    )


class DockerEndpoint(BaseModel):
    """Resolved and validated Docker engine endpoint."""

    model_config = ConfigDict(frozen=True)

    source: str = Field(..., description="Source where the endpoint was configured")
    raw: str = Field(..., description="Raw endpoint as provided by the source")
    base_url: str = Field(..., description="Normalised base URL verified by egress check")
    params: dict[str, Any] = Field(
        default_factory=dict, description="docker.DockerClient initialization parameters"
    )


class EngineSecurityInfo(BaseModel):
    """The security facts a daemon reports about itself, or why it could not report them.

    A fact the daemon omits stays `None`: an omitted key is unreported, not a negative.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    options: tuple[str, ...] | None = Field(
        default=None, description="SecurityOptions entries, such as name=seccomp,profile=builtin"
    )
    pids_limit_supported: bool | None = Field(
        default=None, description="Whether the daemon can apply a pids limit (PidsLimit)"
    )
    error: str | None = Field(
        default=None,
        max_length=CONST_MAX_ERROR_DETAIL_LENGTH,
        description="Why the daemon could not be asked, bounded in length",
    )
