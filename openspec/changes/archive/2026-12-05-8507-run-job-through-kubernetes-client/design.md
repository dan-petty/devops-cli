# Design

## Decisions

- **One seam.** `execute_job` builds `ClusterJobs(context=context)` and uses it for each call. The roadmap Service keeps `ClusterJobs()` with a context of None.
- **The create reuses the CronJob read.** `execute_job` reads the CronJob one time, then gives it to `ClusterJobs.create` with the name and the labels. The create does not read it again, and the deadline of the follow comes from the same read.
- **The call bound limits silence.** Each `ClusterJobs` call has `_request_timeout=(5, 10)`. The client then sends a GET again after a connect error (urllib3 `Retry(3)`), so a silent API server ends a read after at most 60 s. A POST ends after at most 30 s. The bound is not a limit on the total time of a call. The shared `Configuration` of `k8s/api.py` does not change, because every `KubernetesService` user reads it.
- **The follow bound is the deadline plus 300 s.** The API server ends the stream when the container ends, and the Job controller stops the pod at the deadline. A quiet container cannot stay longer than the deadline plus the drain margin. A template with no deadline uses 7200 s.
- **The newest pod.** A stage Job runs a pod again after exit 75, and a disruption makes another pod. `newest_pod` takes the pod with the latest creation time. Each poll reads the pod list again.
- **The wait follows the container.** `container_started` is true for a running container and for one that ended. A one-container template waits for its container, so a pod that fails before the container starts waits for the full start time.
- **Errors in two places.** The calls before the end of the create fail with `job_call_failed`. The wait, the log stream and the exit code read fail with `job_follow_failed`, which names the Job and says that it can still run. Both use `call_errors`, the set that `k8s/lease.py` used: the API reply, `KubernetesContextError`, urllib3 `HTTPError` and `OSError`.
- **The Status message.** `ClusterJobs._refused` reads `body` of the `ApiException` as JSON and adds its `message`, cut at 512 characters. It adds nothing when the body is not a `Status`.
- **The dry run.** Each planned call has a method and a target with the context. The create keeps the Job body in `stdin`.
- **Masked lines.** The follow writes each line with `write_stdout`, which masks secrets.

## Rejected alternatives

- **`KubernetesService.read_pod_logs`.** It sets `tail_lines` (100 by default, 10,000 at most), but `kubectl logs -f` prints the whole log.
- **A `retries` value on the shared `Configuration`.** Every `KubernetesService` user reads it, and the issue bars the change.
- **A second `ClusterJobs.cronjob` read in `create`.** The CronJob would be read twice, and the deadline and the template could come from two reads.
- **A tail of the exit code by phase.** The exit code comes from the container status of the newest pod, as the old jsonpath read took it.
- **A test that replaces the patch of `is_dry_run` with the variable `DEVOPS_CLI_DRY_RUN`.** It fails: the command refuses `--confirm` with the proxy's `--dry-run`. The test keeps its patch.
