"""Waiting for an Argo Workflow to finish."""

from __future__ import annotations

from typing import NoReturn

from devops_cli.argo.crd import ArgoCRDService
from devops_cli.config.constants import CONST_ARGO_WORKFLOW_TERMINAL_PHASES
from devops_cli.config.defaults import (
    DEFAULT_WORKFLOW_POLL_INTERVAL_SECONDS,
    DEFAULT_WORKFLOW_WAIT_TIMEOUT_SECONDS,
)
from devops_cli.core.polling import poll
from devops_cli.exceptions.argo import ArgoWorkflowTimeoutError
from devops_cli.lang import MESSAGES
from devops_cli.models.argo import ArgoWorkflowState


def await_workflow(
    service: ArgoCRDService,
    name: str,
    namespace: str,
    *,
    timeout: float = DEFAULT_WORKFLOW_WAIT_TIMEOUT_SECONDS,
    poll_interval: float = DEFAULT_WORKFLOW_POLL_INTERVAL_SECONDS,
) -> ArgoWorkflowState:
    """Poll a Workflow until it reaches a terminal phase and return its last state.

    The function reads the Workflow at once, then once every `poll_interval` seconds. It raises
    `ArgoWorkflowTimeoutError` when the Workflow is not terminal after `timeout` seconds.
    """

    def give_up(last: ArgoWorkflowState) -> NoReturn:
        raise ArgoWorkflowTimeoutError(
            MESSAGES.argo.workflow_wait_timeout.format(name=name, seconds=timeout),
            resource=name,
            namespace=namespace,
        )

    return poll(
        lambda: service.get_workflow(name, namespace),
        lambda state: state.phase in CONST_ARGO_WORKFLOW_TERMINAL_PHASES,
        interval=poll_interval,
        timeout=timeout,
        on_timeout=give_up,
    )


__all__ = ["await_workflow"]
