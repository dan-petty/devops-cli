# Proposal: #8507

## Why

`devops k8s run-job` runs kubectl for every read and for the log follow (#8507). `devops roadmap implement --item` outside a runner and the Job part of `devops k8s browser-check` call the same code. Each kubectl read has a bound of 1,800 s. The log follow has a bound of 7,500 s. The stage CronJob has `activeDeadlineSeconds: 10800`, so a followed stage Job that runs more than 7,500 s ends the follow with `subprocess.TimeoutExpired` before the Job ends.

The project already has the Kubernetes client seam: `KubernetesService`, `ClusterJobs` and `PodLogStream`. The roadmap Service uses it for its own Jobs. The calls of `ClusterJobs` have no `_request_timeout`, so a call has no bound at all.

## What Changes

- `ClusterJobs` takes an optional `context`. Each call has `_request_timeout=(5, 10)`. The error of a refused call shows the `message` of the `Status` body. New methods: `newest_pod` and `follow_log`.
- `cluster_jobs.py` reads the CronJob, lists the running Jobs, creates the Job, reads the pods and follows the log through `ClusterJobs`. It starts no kubectl child. The three waits use `core.polling.poll`, and the two `ast-grep-ignore` lines are gone.
- The follow reads the log of the newest pod with no tail limit. Its read bound is the `activeDeadlineSeconds` of the CronJob plus 300 s.
- The start wait follows the container, not the phase of the pod. `MESSAGES.k8s.job_not_started` is deleted.
- A read error, a stream error or a refusal ends run-job with exit 1 and a message. After the create, the message names the Job.
- The dry run lists the API calls with their context. It keeps the Job body under the create.
- `browser-check` resolves `--context` one time with `resolve_context` and gives it to the Job and to the label probe.
- `call_errors` and `described_call_error` move from `k8s/lease.py` to `k8s/api.py`, so both modules use one set of errors.
- Tests: `FakeJobs` is deleted. The tests of `run-job`, `roadmap implement --item` and the Job part of `browser-check` use `FakeCluster`, `ProcessFake` and the `clock` fixture.
- `docs/CLUSTER.md` and `HELP.k8s.run_job_dry_run` no longer say "kubectl requests". `HELP.k8s.run_job_start_timeout` names the container wait. `docs/commands/k8s.md` is generated again.

## Capabilities

### Modified Capabilities

- `roadmap-implement-runner`: `run-job` calls the Kubernetes API through the client, with call bounds, the newest pod and clear errors.
- `k8s-browser-check`: the check Job is made through the Kubernetes API, and the context is resolved one time.

## Impact

- `src/devops_cli/commands/k8s/cluster_jobs.py`, `commands/k8s/browser_check.py`, `k8s/cluster_job_api.py`, `k8s/api.py`, `k8s/lease.py`, `lang/en/messages.py` and `lang/en/help.py`.
- `docs/CLUSTER.md` and `docs/commands/k8s.md`.
- The calls of `ClusterJobs` by the roadmap Service now have a bound, and its refusal text can carry a `Status` message. Its context stays None.
- `run-job` and `roadmap implement --item` outside a runner need no kubectl on PATH. `browser-check` still needs it for the label probe.
- `browser-check` without `--context` now uses the configured context for the Job and for the label probe, not the current context of the kubeconfig.

## Feasibility

- The issue names `kubernetes` 37.0.3. `uv run python` shows `kubernetes.__version__ == "37.0.3"`. `RESTClientObject.request` takes `_request_timeout` as a number or as a `(connect, read)` pair.
- The CronJob manifests set `activeDeadlineSeconds`: 7200 in `cronjob.yaml` and `cronjob-runner.yaml`, 10800 in `cronjob-stage.yaml`.
- Claim of the issue that is false: step 4 says that `DEVOPS_CLI_DRY_RUN=true` can replace the patch of `roadmap_jobs.is_dry_run` in `test_an_exported_dry_run_wins_over_confirm`. With the variable set, the lazy proxy adds `--dry-run` to the arguments of `roadmap implement`, and `--confirm` with it ends with "Pass one of --dry-run, --plan and --confirm, not more." and exit 1. The test keeps its patch, with a comment, and this change does not decide the behavior.

## Existing Tool Considered

The Kubernetes Python client (pinned, 37.0.3) through `ClusterJobs` and `PodLogStream`, and `core.polling.poll` (tenacity). The change adds no dependency. It removes the kubectl argv builders and the three hand loops. New code is two methods of `ClusterJobs`, two pod readers and two messages. The cost is one pull request of about 40k tokens and 2 hours.
