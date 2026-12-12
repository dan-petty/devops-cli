# Design

## Decisions

### 1. A CronJob runs the step outside the Service (design C)

CronJob `roadmap-incident` runs `devops roadmap step incident --confirm` every 10 minutes. It is a plain CronJob, as `openrouter-reconcile` and `repos-drift` are: the runner image that the environment pins, the security context of those pods, `automountServiceAccountToken: false`, no `valkey-client` label and no model key. It takes one key of Secret `devops-cli`, `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, through `secretKeyRef`.

The times nest: each Alertmanager read waits at most `CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS` (60 s) for an answer, and each GitHub read at most `DEFAULT_GH_SESSION_READ_TIMEOUT_SECONDS` (60 s). Each read is shorter than `activeDeadlineSeconds` (480 s), which is shorter than the interval (600 s). Thus a read with no answer fails the step with its error line before the deadline stops the pod. `concurrencyPolicy: Forbid` keeps one run at a time, and `startingDeadlineSeconds: 300` lets a late start wait for the next slot. `backoffLimit: 0`: the next slot runs the step again. The history limits keep 1 Job that succeeded and 3 Jobs that failed.

There is still one writer of incident issues for the cluster triggers, as the owner decision of 2026-11-13 in #5471 asks.

### 2. The step reads no shared state

The step calls `run_incident_job` with `include_repo_triggers=False` and `include_slo_triggers=False`, as the row `incident_cluster` did in effect: that row gave no SLO-budget states, so it evaluated the Alertmanager triggers only. The step never calls `roadmap_state_tier`, `SharedState` or `install_shared_windows`, so a missing sentinel, a store that is down or a Service that crash-loops cannot stop it. The GitHub session of the pod paces its requests with its own limiter in memory.

The load on the shared GitHub budget, which the step does not count in (ADR 0069): 0 GitHub requests in a run with no signal. In a run with signals, 1 token exchange and 2 timeline reads, and for each new signal 1 search, 1 assignee check while `roadmap.incident.commander` is set, and 1 write, or on a repeat 1 search, 1 list of the comments and at most 1 comment. One run each 10 minutes.

### 3. The step writes only in mode `on` with `--confirm`

As in `pages-health` and `usage-errors`, the mode `roadmap.incident.mode` decides whether the step writes, and `--confirm` only lets mode `on` write. Without `--confirm`, the step evaluates the triggers in mode `plan` and prints the signals. Mode `off` sends no request. `--dry-run` sends no request and prints the requests that a run would send.

### 4. The step resolves its repository from the settings

The incident issues of the cluster go to the first repository of `service.repos`, as the row `incident_cluster` did. `--repo` overrides it. With no `--repo` and no `service.repos`, the step exits 1 and asks for `--repo`. The pod has no checkout, so the step does not read a git remote.

### 5. A failed Alertmanager read fails the Job

The step prints one error line and exits 1 when the Alertmanager read fails or gets no answer in its time limit, so the Job ends `Failed` and `KubeJobFailed` fires. The next slot runs the step again.

### 6. The commander is the assignee of a new incident issue

`roadmap.incident.commander` holds a GitHub login, with no default. The login follows the rule of `service.github_app.installation_ids`: one name segment with no dot. `run_incident_job` gives it to `raise_incident_alarm`, which gives it to `GitHubClient.create_issue` as `assignees`. A repeat comment assigns nobody. GitHub refuses a new issue with HTTP 422 when it cannot assign a login of `assignees`, for example a login with no access to the repository, or a login that is suspended or renamed. Then no incident issue opens. Thus `raise_incident_alarm` first reads `GET /repos/{repo}/assignees/{login}` (`GitHubClient.can_be_assigned`). A 204 adds the login to `assignees`. A 404 opens the issue with no assignee and logs a warning. `docs/guidelines/sre.md` names the owner as the incident commander.

### 7. The Service loses the row `incident_cluster`

`NO_MODEL_ROWS` loses the row, `_run_incident_cluster_adapter` goes away and `build_stub_table` loses its entry. The row `incident` stays, with `include_global_triggers=False`. No Service code reads Alertmanager after this, so `roadmap-service-egress` loses its rule to TCP 9093. The homelab ingress peer of `roadmap-service` stays until the release is live, and a homelab item then removes it.

### 8. The token stays the default token of the App

No set of `ROW_TOKEN_PERMISSIONS` belongs to the incident triggers, and a new set needs an owner approval. So the step asks for the token that a process of the App with no token repository asks for: `CONST_GITHUB_APP_TOKEN_PERMISSIONS` and `CONST_GITHUB_APP_METRICS_TOKEN_PERMISSIONS`, the set of the Service that the row `incident_cluster` used. A follow-up item proposes an incident set (tasks.md, Workflow follow-up).

## Rejected alternatives

- **A critical route with a channel mention, in dan-petty/homelab only**: rejected, because it opens no incident issue, and the mention reaches nobody today: no push device and no mail relay.
- **A fallback with no store in the lane worker of the Service**: rejected, because it works only while a Service pod runs and holds the Lease, it adds about 300 lines and a fail-open branch to the fail-closed round path, and it changes the center of ADR 0047.
- **An Argo CronWorkflow**: rejected, because the step needs no artifact and no fan-out, and the Argo controller is one more component that must be up for the responder to run.
- **An alert when `incident_cluster` has no success for 1 hour**: rejected, because it adds a post to the chat route that nobody read, and the CronJob has its own liveness signals.
- **keephq/keep**: rejected, because it adds a service, a database and a credential, and it does not hold the incident rules of this repository.
