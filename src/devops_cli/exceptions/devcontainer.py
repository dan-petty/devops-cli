"""DevContainer exception definitions for devops-cli."""

from __future__ import annotations

from devops_cli.exceptions.base import DevOpsCLIError


class AgentStateError(DevOpsCLIError):
    """Raised when agent state cannot move to or from an archive."""

    error_code = "AGENT_STATE_ERROR"
