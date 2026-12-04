"""The size of a runner Job: one row (#3193, #8213, #8488).

A runner Job runs the checks of the repository, so a Job needs the memory of one test run, and a
plan of few files does not lead to a smaller run. A measured run of the devops-cli suite with 2
workers needed 9.7 GiB at 75 % of the suite and still grew, so a row with 2 CPUs and 5Gi is too
small, and 2 workers need no less memory than 4. Only the row of 4 CPUs and 16Gi (the top of the 12
to 16 GiB that the owner set) clears a run that the kernel killed at 11Gi, so the table holds that
row and no other. The CPU of the row is the request, the limit and the worker count of `pytest-xdist`,
which counts the CPUs of the node and not of the pod (#2806). The memory of the row is the
request and the limit (#7422). The scheduler places a pod by its request only, and the kernel
cannot take memory back from a process. So a Job with a limit above its request can go to a node
that cannot hold the limit, and then takes memory from the other pods of the node. The row has 4
CPUs: on 1 CPU the pre-push check of devops-cli does not end in its 40 s (#8005).

The admission policy `roadmap-service-jobs` admits the row of this table and no other size
(`k8s/devops/roadmap-service/admissionpolicy.yaml`). A person who changes the row changes the
policy in the same pull request.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

# The Job variable that bounds the workers of the test runner to the CPU limit of the pod.
WORKERS_VARIABLE: Final[str] = "PYTEST_XDIST_AUTO_NUM_WORKERS"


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


# The peak is the working set of the container `agent` in the implement Job pods that the kernel
# killed at the old row of 11Gi (11,264 MiB): over 7 days they reached 11,217 MiB (99.6 % of that
# limit), so a run needs more than that (#8488). A complete run that did not die peaked at 8.80 GB
# (#8213), the wrong baseline, because a run that ends is not a run that needs the most. The peak
# of 11,217 MiB is 68.5 % of 16Gi, below the 80 % room of T1 in docs/guidelines/kubernetes.md. A
# run with 2 workers and 12 GiB reached 9.7 GiB of anonymous and kernel memory at 75 % of the suite
# and was still growing, so a smaller row has no run that ends. A second row needs its own
# measurement of a run that needs the most.
RUNNER_SIZES: Final[tuple[RunnerSize, ...]] = (
    RunnerSize(
        cpu="4",
        memory="16Gi",
        sample="the implement Job pods that the kernel killed at 11Gi, 4 workers (#8488)",
        peak_bytes=11217 * 1024**2,
    ),
)
