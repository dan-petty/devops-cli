"""Argo Rollouts progressive delivery orchestration."""

from __future__ import annotations

import logging
from collections.abc import Callable

from devops_cli.argo.crd import ArgoCRDService, get_argo_crd_service
from devops_cli.config.defaults import DEFAULT_K8S_NAMESPACE
from devops_cli.core.validation import validate_k8s_name
from devops_cli.exceptions.argo import ArgoError
from devops_cli.models.argo import ArgoRolloutState

logger = logging.getLogger(__name__)


def promote_rollout(
    name: str,
    namespace: str = DEFAULT_K8S_NAMESPACE,
    full: bool = False,
    dry_run: bool = False,
) -> bool:
    """Promote an Argo Rollout to its next step or to full release."""
    return _mutate_rollout(
        name, namespace, dry_run, lambda svc: svc.promote_rollout(name, namespace, full=full)
    )


def abort_rollout(
    name: str,
    namespace: str = DEFAULT_K8S_NAMESPACE,
    dry_run: bool = False,
) -> bool:
    """Abort an in-progress Argo Rollout and revert to the stable revision."""
    return _mutate_rollout(name, namespace, dry_run, lambda svc: svc.abort_rollout(name, namespace))


def restart_rollout(
    name: str,
    namespace: str = DEFAULT_K8S_NAMESPACE,
    dry_run: bool = False,
) -> bool:
    """Restart an Argo Rollout across all pods."""
    return _mutate_rollout(
        name, namespace, dry_run, lambda svc: svc.restart_rollout(name, namespace)
    )


def _mutate_rollout(
    name: str,
    namespace: str,
    dry_run: bool,
    mutate: Callable[[ArgoCRDService], ArgoRolloutState],
) -> bool:
    """Validate inputs and apply a Rollout control-plane patch through the Kubernetes API."""
    validate_k8s_name(name, "rollout name")
    validate_k8s_name(namespace, "namespace", namespace=True)

    if dry_run:
        return True

    try:
        mutate(get_argo_crd_service())
    except ArgoError as exc:
        logger.debug("Rollout '%s' mutation failed in namespace '%s': %s", name, namespace, exc)
        return False
    return True
