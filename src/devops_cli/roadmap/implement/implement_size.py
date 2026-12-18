"""The size of a runner Job: one row of a ladder for each measured job type (#3193, #8213, #8488,
#9813, #9828).

A runner Job runs the checks of the repository, so the implement Job needs the memory of one test
run, and a plan of few files does not lead to a smaller run. A measured run of the devops-cli suite
with 2 workers needed 9.7 GiB at 75 % of the suite and still grew, so a row with 2 CPUs and 5Gi is
too small for it, and 2 workers need no less memory than 4. Over 7 days to 2026-12-14, 97 implement
pods peaked at 15,438 MiB (94 % of the old 16Gi row), so the owner rule (peak plus 50 %, rounded up
to a whole GiB) sizes the first row at 4 CPUs and 23Gi (#9828). The fix-checks Job runs the same
checks and keeps that row too: over 30 days 1 of 38 fix-checks pods reached 14,572 MiB. The
infra-apply Job had no pod in 7 days, so no measurement shows that it needs less. The review and
infra-plan Jobs have a measurement of their own now (#10535): with the first row they asked for
4 CPUs and 23Gi and used at most 414 MiB, and the scheduler preempted them on a node that had no
free CPU request for the pods of the GitHub Actions runner (dan-petty/homelab#1753).

The docs-audit and fix-conflict Jobs do not run a whole suite. The owner decided (2026-12-14) to
size each job type by its measurement: the request is the peak of 7 days plus 50 %, the limit
equals the request, and the large row stays only where the peak needs it. A request of 16 GiB for a
Job that uses 1 GiB held the memory of the node, so the branch gate queued behind it (#9756). So the
ladder has one row for each job type that a measurement sizes, and `runner_size` gives the row of
a job type.

The CPU of the row is the request, the limit and the worker count of `pytest-xdist`, which counts
the CPUs of the node and not of the pod (#2806). The memory of the row is the request and the limit
(#7422). The scheduler places a pod by its request only, and the kernel cannot take memory back
from a process. So a Job with a limit above its request can go to a node that cannot hold the
limit, and then takes memory from the other pods of the node. A row with 1 CPU is for a Job that
runs no check of the repository: on 1 CPU the pre-push check of devops-cli does not end in its 40 s
(#8005).

The admission policy `roadmap-service-jobs` admits the rows of this table and no other size
(`k8s/devops/roadmap-service/admissionpolicy.yaml`). A person who changes a row changes the policy
in the same pull request; a test evaluates the policy for each row and for sizes that are not on
the ladder.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from devops_cli.github.repo_ref import ServiceRow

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


MIB: Final[int] = 1024**2

# The row of the implement Job, of the fix-checks Job and of each job type with no measurement of
# its own. The 7 days to 2026-12-14 show a highest working set of 15,438 MiB over 97 implement pods
# (94 % of the old 16Gi row). Adding 50 % gives 23,157 MiB, which rounds up to 23Gi, keeping the
# peak at 65.5 % of the limit (within the 80 % room of T1 in docs/guidelines/kubernetes.md). A node
# capacity check on 2026-12-14 confirmed that all three large cluster nodes hold 23Gi of free
# request headroom with existing pods counted (#9828).
_LARGE: Final[RunnerSize] = RunnerSize(
    cpu="4",
    memory="23Gi",
    sample="the implement Job pods of 7 days, 97 pods, up to 15,438 MiB (#9828)",
    peak_bytes=15438 * MIB,
)
# The rows below come from the 7 days to 2026-12-14: the highest working set of the container
# `agent` over the pods of the job type, from the cadvisor series of the cluster (#9813). Each
# memory is the peak plus 50 %, rounded up to a whole GiB, or to 512 MiB under 1 GiB. The fix-checks
# Job keeps the first row: its 7-day peak was 6,166 MiB over 9 pods, but over 30 days 1 of 38 pods
# reached 14,572 MiB, which 10Gi would kill. It gets its own row after a longer sample.
# The docs-audit Job runs a model and reads documents. Its highest 1-minute CPU rate was 1.62.
_DOCS_AUDIT: Final[RunnerSize] = RunnerSize(
    cpu="3",
    memory="6Gi",
    sample="the docs-audit Job pods of 7 days, 119 pods, up to 3,748 MiB (#9813)",
    peak_bytes=3748 * MIB,
)
# The fix-conflict Job settles a rebase with `uv lock` and a model. Its highest 5-minute CPU rate
# was 0.03, so 1 CPU is the smallest row that the worker count accepts. The sample is thin (7 pods),
# and the row leaves 185 MiB over the peak. The review Job reads a diff and calls a model. The 7
# days to 2026-12-18 show 82 review pods with a highest working set of 293 MiB and a highest
# 5-minute CPU rate of 0.04 (#10535), so it takes the same row. `prepare` and `publish` carry a 2Gi limit above their
# request, so for this row the claim that no pod takes memory from another is weaker.
_SMALL: Final[RunnerSize] = RunnerSize(
    cpu="1",
    memory="512Mi",
    sample=(
        "the fix-conflict Job pods of 7 days, 7 pods, up to 327 MiB (#9813), and the review Job pods"
        " of 7 days, 82 pods, up to 293 MiB (#10535)"
    ),
    peak_bytes=327 * MIB,
)

# The infra-plan Job runs a plan of the infrastructure code. The same 7 days show 100 pods with a
# highest working set of 414 MiB and a highest 5-minute CPU rate of 0.36 (#10535). Adding 50 % gives
# 621 MiB, which rounds up to 1Gi.
_INFRA_PLAN: Final[RunnerSize] = RunnerSize(
    cpu="1",
    memory="1Gi",
    sample="the infra-plan Job pods of 7 days, 100 pods, up to 414 MiB (#10535)",
    peak_bytes=414 * MIB,
)

# The ladder, the largest row first. The first row is the default of `runner_size`.
RUNNER_SIZES: Final[tuple[RunnerSize, ...]] = (_LARGE, _DOCS_AUDIT, _INFRA_PLAN, _SMALL)

_OWN_ROWS: Final[dict[ServiceRow, RunnerSize]] = {
    ServiceRow.DOCS_AUDIT: _DOCS_AUDIT,
    ServiceRow.FIX_CONFLICT: _SMALL,
    ServiceRow.REVIEW: _SMALL,
    ServiceRow.INFRA_PLAN: _INFRA_PLAN,
}


def runner_size(row: ServiceRow) -> RunnerSize:
    """The row of the ladder for the job type `row`: its own row when a 7-day measurement sizes
    it, else the first row."""
    return _OWN_ROWS.get(row, RUNNER_SIZES[0])
