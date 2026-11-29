"""System and workstation status endpoints."""

from __future__ import annotations

import platform
import shutil
import sys

from fastapi import APIRouter
from pydantic import BaseModel, Field

from devops_cli import __version__
from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.telemetry.tracer import get_tracer

router = APIRouter(prefix="/api/v1", tags=["Status"])


class ToolStatus(BaseModel):
    """Tool availability indicators."""

    installed: bool
    path: str | None = None


class PauseStatus(BaseModel):
    """Active maintenance pause window."""

    until: str


class SystemStatusResponse(BaseModel):
    """Workstation status response schema."""

    version: str = Field(default=__version__, description="DevOps CLI version")
    python_version: str = Field(..., description="Python interpreter version")
    platform: str = Field(..., description="Host OS platform")
    tools: dict[str, ToolStatus] = Field(..., description="Available CLI tools")
    telemetry_enabled: bool = Field(..., description="Whether OpenTelemetry is enabled")
    pause: PauseStatus | None = Field(
        default=None, description="Active maintenance pause end time when paused"
    )


@router.get(
    "/status",
    response_model=SystemStatusResponse,
    summary="Workstation and toolchain status",
)
async def get_system_status() -> SystemStatusResponse:
    """Inspect workstation tool availability, Python runtime, and telemetry."""
    tools_to_check = [
        "uv",
        "docker",
        "kubectl",
        "helm",
        "minikube",
        "tofu",
        "terraform",
        "ollama",
        CONST_GH_CLI,
    ]
    from pathlib import Path

    tool_status: dict[str, ToolStatus] = {}
    for tool in tools_to_check:
        tool_path = shutil.which(tool)
        masked_path = f"[bin]/{Path(tool_path).name}" if tool_path else None
        tool_status[tool] = ToolStatus(
            installed=tool_path is not None,
            path=masked_path,
        )

    from devops_cli.roadmap.pause import format_utc_iso, read_maintenance_pause

    tracer = get_tracer()
    paused_until = read_maintenance_pause()
    pause = PauseStatus(until=format_utc_iso(paused_until)) if paused_until is not None else None

    return SystemStatusResponse(
        version=__version__,
        python_version=sys.version.split()[0],
        platform=platform.platform(),
        tools=tool_status,
        telemetry_enabled=tracer.enabled,
        pause=pause,
    )
