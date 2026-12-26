# Tasks

## 1. The sandbox

- [x] 1.1 Add the kube-linter checks `agent-pod-sandbox` and `gvisor-argo-volume`. The first one names both templates of `main`.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 1.2 Set the class, the three annotations and `tini -s` in the two templates, and the node selector and the request of `prepare`.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 2. Documents

- [x] 2.1 Name the class in `SECURITY.md`, ADR 0061, `docs/CLUSTER.md`, `docs/SERVICE_PATTERNS.md` and `k8s/README.md`.
  - Verification: `$ uv run devops docs check`

## 3. After the release

The first unit of each job, in this order. Take the class out (group 4) when a check fails because of `runsc`.

- Pending an agent: `kubectl get pod -n devops <pod> -o jsonpath='{.spec.runtimeClassName} {.spec.terminationGracePeriodSeconds} {.metadata.annotations}'` gives `gvisor`, `120` and the three annotations, for the `agent` pod of `roadmap-implement` and the pod of `roadmap-stage`.
- Pending an agent: `kubectl exec -n devops <pod> -c <container> -- uname -r` ends with `-gvisor`. The container is `main` in `roadmap-implement` and `agent` in `roadmap-stage`.
- Pending an agent: `kubectl get pod -n devops <pod> -o jsonpath='{.status.initContainerStatuses[?(@.name=="gateway-proxy")].ready}'` gives `true`, and the result line of the unit counts a model call. The sidecar is an init container, so `containerStatuses` does not hold it.
- Pending an agent: the step has the phase Succeeded at most 10 s after `main` ended with exit code 0. Compare `terminated.finishedAt` of `main` with the end of the node in the status of the Workflow.
- Pending an agent: in the agent container, a Python process sets `PR_SET_DUMPABLE` to 0, and a child of the same user gets a permission error for `/proc/<pid>/environ` of that process.
- Pending an agent: `kubectl get pod -n devops <stage-pod> -o jsonpath='{.spec.containers[?(@.name=="agent")].command}'` holds `tini -s -- devops` after `argoexec emissary`. PID 1 is `argoexec`, so `/proc/1/cmdline` does not start with `tini`.

Then the trial: 5 units of each job for this repository. Compare them with the last 10 units under runc before the change, each with 1 attempt:

| Median of 10 units (smallest to largest) | `roadmap-stage` | `roadmap-implement` |
| --- | --- | --- |
| Whole unit | 1072 s (433 to 1418) | 868 s (538 to 2174) |
| `prepare` | 153 s (52 to 182) | 113 s (102 to 138) |
| `agent` | 558 s (301 to 786) | 546 s (241 to 1866) |
| `publish` | 313 s (33 to 335) | 137 s (130 to 152) |
| Longest `pre-commit` run in `agent` | 40.7 s (6.4 to 45.7) | 41.9 s (39.8 to 53.9) |
| Peak working set of the agent container | 2.69 GiB (0.44 to 3.78) | 2.34 GiB (1.12 to 3.96) |
| Result | 7 staged, 1 failed, 2 skipped | 10 drafted |

- Pending an agent: read the times from the three `cli.roadmap` spans and the longest `subprocess.pre-commit` span of each unit with `uv run devops telemetry profile --trace-id <id> --json`. The Workflow has the trace id in the annotation `workflows.argoproj.io/trace-id`, and its record expires after 24 hours.
- Pending an agent: read the memory with `kubectl top pod -n devops <pod> --containers` each minute while the unit runs. The series `container_memory_working_set_bytes` reads 0 for each container under the class, and it has no value for the whole pod.
- Pending an agent: comment the table and the decision on #11325. Keep the class when no unit fails because of `runsc` and the median time of `agent` grows by 25% at most. No record holds the time of `make install`, so the longest `pre-commit` run takes its place. The time of `agent` depends on the task and on the model, so give the ratio of the `pre-commit` run beside it: it changes little from unit to unit.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).

## 4. The way back

- Revert the pull request and release. A unit that runs at that time keeps its runtime until it ends.
- To take out the class only, delete the two `podSpecPatch` entries with `runtimeClassName` and the check `agent-pod-sandbox`. The annotations, `tini -s` and the node selector do no harm under runc.
- Record the cause on #11325, and add a line to the status history of ADR 0061.
