"""CronJob template selection for runner Jobs (#10536).

Runner Job CPU and memory sizes live in the suspended CronJob manifests under
`k8s/devops/runner-sizes/`, not in Python code:

- `devops-cli-runner` (default): 4 CPU, 23Gi (`implement`, `fix-checks`, `infra-apply`)
- `devops-cli-runner-docs-audit`: 3 CPU, 6Gi (`docs-audit`)
- `devops-cli-runner-fix-conflict`: 1 CPU, 512Mi (`fix-conflict`, `review`)
- `devops-cli-runner-infra-plan`: 1 CPU, 1Gi (`infra-plan`)

The admission policy `roadmap-service-jobs` admits those same four sizes, with each limit equal
to its request and `PYTEST_XDIST_AUTO_NUM_WORKERS` equal to the CPU limit (#2806, #7422). The
Service selects the CronJob template for each `ServiceRow`, reads its `agent` container CPU, and
sets `PYTEST_XDIST_AUTO_NUM_WORKERS` to match.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

from devops_cli.config.constants import CONST_RUNNER_PHASE_AGENT
from devops_cli.exceptions.k8s import ClusterJobError
from devops_cli.github.repo_ref import ServiceRow
from devops_cli.k8s.cluster_job import (
    JOB_NAMESPACE,
    RUNNER_DOCS_AUDIT_TEMPLATE,
    RUNNER_FIX_CONFLICT_TEMPLATE,
    RUNNER_INFRA_PLAN_TEMPLATE,
    RUNNER_TEMPLATE,
    JobTemplate,
    phase_containers,
    template_container,
)

# The Job variable that bounds the workers of the test runner to the CPU limit of the pod.
WORKERS_VARIABLE: Final[str] = "PYTEST_XDIST_AUTO_NUM_WORKERS"

_OWN_TEMPLATES: Final[dict[ServiceRow, JobTemplate]] = {
    ServiceRow.DOCS_AUDIT: RUNNER_DOCS_AUDIT_TEMPLATE,
    ServiceRow.FIX_CONFLICT: RUNNER_FIX_CONFLICT_TEMPLATE,
    ServiceRow.REVIEW: RUNNER_FIX_CONFLICT_TEMPLATE,
    ServiceRow.INFRA_PLAN: RUNNER_INFRA_PLAN_TEMPLATE,
}


def runner_template(row: ServiceRow) -> JobTemplate:
    """Return the CronJob template for runner Job row `row`."""
    return _OWN_TEMPLATES.get(row, RUNNER_TEMPLATE)


def template_cpu(cronjob: Mapping[str, Any], template: JobTemplate) -> str:
    """Return the CPU request of the `agent` container (or template container) of `cronjob`."""
    pod_spec = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    target = CONST_RUNNER_PHASE_AGENT if phase_containers(pod_spec) else None
    container = template_container(pod_spec, template, target)
    cpu = (container.get("resources") or {}).get("requests", {}).get("cpu")
    if not cpu:
        raise ClusterJobError(
            f"CronJob {JOB_NAMESPACE}/{template.cronjob} container {container['name']} "
            "has no CPU request"
        )
    return str(cpu)
