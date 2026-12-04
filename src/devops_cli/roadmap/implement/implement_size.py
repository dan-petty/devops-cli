"""The size of a runner Job: one row (#3193, #8213).

A runner Job runs the checks of the repository, so a Job needs the memory of one test run, and a
plan of few files does not lead to a smaller run. A measured run of the devops-cli suite with 2
workers needed 9.7 GiB at 75 % of the suite and still grew, so a row with 2 CPUs and 5Gi is too
small, and 2 workers need no less memory than 4. Only the row of 4 CPUs and 12Gi has two complete
live runs, so the table holds that row and no other. The CPU of the row is the request, the limit
and the worker count of `pytest-xdist`, which counts the CPUs of the node and not of the pod
(#2806). The memory of the row is the request and the limit (#7422). The scheduler places a pod by
its request only, and the kernel cannot take memory back from a process. So a Job with a limit
above its request can go to a node that cannot hold the limit, and then takes memory from the
other pods of the node. The row has 4 CPUs: on 1 CPU the pre-push check of devops-cli does not end
in its 40 s (#8005).

The admission policy `roadmap-service-jobs` admits the row of this table and no other size
(`k8s/devops/roadmap-service/admissionpolicy.yaml`). A person who changes the row changes the
policy in the same pull request.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

# The Job variable that bounds the workers of the test runner to the CPU limit of the pod.
WORKERS_VARIABLE: Final[str] = "PYTEST_XDIST_AUTO_NUM_WORKERS"
_GB: Final[int] = 10**9


@dataclass(frozen=True)
class RunnerSize:
    """One row of the table: the CPU and the memory of a Job, each the request and the limit, and
    the measurement that sets the memory. `peak_bytes` is at most 80 % of the memory."""

    cpu: str
    memory: str
    sample: str
    peak_bytes: int

    @property
    def env(self) -> dict[str, str]:
        """The worker count of the test runner: the CPU limit of the same Job."""
        return {WORKERS_VARIABLE: self.cpu}

    def resources(self) -> dict[str, dict[str, str]]:
        """The requests and limits that replace those of the template: each limit equals its
        request."""
        values = {"cpu": self.cpu, "memory": self.memory}
        return {"requests": dict(values), "limits": dict(values)}


# The peak is the working set of the container `agent` in each of the two complete runs of the
# checks of devops-cli in the implement Job 8122: 8,389 MiB and 8,342 MiB, which is at most 8.80 GB
# (68.3 % of 12Gi) (#8213, #8488). The peak is at most 80 % of the memory, the room of T1 in
# docs/guidelines/kubernetes.md. A run with 2 workers and 12 GiB reached 9.7 GiB of anonymous and
# kernel memory at 75 % of the suite and was still growing, so a smaller row has no run that ends.
# A second row needs its own measurement of a complete run.
RUNNER_SIZES: Final[tuple[RunnerSize, ...]] = (
    RunnerSize(
        cpu="4",
        memory="12Gi",
        sample="the two complete runs of the checks of the implement Job 8122, 4 workers (#8213)",
        peak_bytes=int(8.80 * _GB),
    ),
)
