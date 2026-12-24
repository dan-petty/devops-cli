---
status: accepted
date: 2026-12-12
decision-makers: [owner]
issue: 9469
amends: ["0047"]
body-hash: 3533ac8e7f966a40a8af358d1b8baa9496e77178d84ad58b07f260143edfb410
---

# The incident step runs outside the Service rounds

## Context and Problem Statement

The critical alert `ValkeyRoadmapSentinelMissing` fired from 2026-12-11T04:32Z for about 18 hours, and no job opened an incident issue (#9469). The rows `incident` and `incident_cluster`, which open the incident issues, were rows of the lane rounds of the roadmap Service. [ADR 0047](0047-valkey-keys-are-coordination-keys-or-cache-keys.md) makes each round fail closed when `valkey-roadmap` holds no `roadmap:v1:sentinel`. So the outage of the store also stopped the job that reports it. The responder ran inside the component that failed.

ADR 0047, section Request budget and replicas, says: "A job leaves the Service pod only when its requests count in the shared budget." The shared budget lives in `valkey-roadmap`. A responder that counts its requests there stops with the store.

## Decision Drivers

- A critical alert that fires for 30 minutes or more gets an incident issue, also when the Service or `valkey-roadmap` is down (`docs/guidelines/sre.md`, trigger 3, rule SRE6).
- One writer of incident issues for the cluster triggers, as the owner decision of 2026-11-13 in #5471 asks.
- Use the open tools of the cluster: a Kubernetes CronJob and a NetworkPolicy.
- Keep the fail-closed round path of ADR 0047 as it is.
- Add no credential.

## Considered Options

- **A CronJob that runs the step with no shared state**: chosen.
- **A critical route with a channel mention, in the environment tree only**: rejected, because it opens no incident issue, and the mention reaches nobody today.
- **A fallback with no store in the lane worker of the Service**: rejected, because it adds a fail-open branch to the fail-closed rounds and needs a running Service pod.
- **keephq/keep as the receiver of the alerts**: rejected, because it adds a service, a database and a credential, and it lacks the incident rules.

## Decision Outcome

Chosen option: "A CronJob that runs the step with no shared state", because the standard scheduler runs the responder apart from the components that it watches.

- CronJob `roadmap-incident` runs `devops roadmap step incident --confirm` every 10 minutes. The step reads the Alertmanager alerts. It opens or comments on the incident issue of each signal in the first repository of `service.repos`.
- The step reads no key of `valkey-roadmap` and installs no shared request window. Its GitHub session paces its requests with its own limiter. This is an exception to the rule of ADR 0047 that a job leaves the Service pod only when its requests count in the shared budget.
- The load that the shared budget does not count: 0 GitHub requests in a run with no signal. A run with signals sends 1 token exchange and 2 timeline reads. Each new signal adds 1 search, 1 assignee check while `roadmap.incident.commander` is set, and 1 write. Each repeat adds 1 search, 1 read of the comments and at most 1 comment. One run each 10 minutes.
- The Service loses the row `incident_cluster`. The row `incident`, with the triggers of each repository, stays in the rounds.
- The pod has no `valkey-client` label, no model key and no ServiceAccount token. It takes the App key through `secretKeyRef`. Its NetworkPolicy adds one egress rule, to Alertmanager in namespace `monitoring` on TCP 9093.
- A new incident issue gets the login of `roadmap.incident.commander` as its assignee.

### Consequences

- Good, because an outage of `valkey-roadmap` or of the Service does not stop the incident issue of the alert that reports it.
- Good, because the CronJob has its own liveness signals: `kube_cronjob_status_last_successful_time` and `KubeJobFailed`.
- Bad, because the shared hourly window does not count the requests of the step, so the installation can pass its self-cap by the load above.
- Bad, because the token of the step asks for the permissions of the Service, not a set of its own.
- Neutral, because the series `devops_cli_service_jobs_total{row="incident_cluster"}` stops.

### Confirmation

`tests/commands/test_roadmap_step_incident.py` runs the step while the store holds no sentinel and a critical alert fires. The step opens the issue, sends no command to the store and leaves no request gate. `tests/roadmap/test_roadmap_incident.py` shows that the due table holds no row `incident_cluster`. After the release, an agent reads `kube_cronjob_status_last_successful_time{cronjob="roadmap-incident"}`.

## More Information

- [ADR 0047](0047-valkey-keys-are-coordination-keys-or-cache-keys.md), section Request budget and replicas, holds the rule that this record amends.
- [docs/CLUSTER.md](../CLUSTER.md#incident-responder) gives the pod, its access and the steps of a run now.
- Issues `#9469`, `#9468`, `#5471`, `#5477`.

## Status History

2026-12-12: Amends ADR 0047, section Request budget and replicas (#9469).
2026-12-12: Fact out of date: an open incident issue with no assignee also gets the login of `roadmap.incident.commander` on the next page of its class (#9613).
2026-12-12: Fact out of date: a repeat on an open incident issue with no assignee also adds 1 assignee check and 1 assignee write (#9613).
2026-12-14: Fact out of date: the token of the step asks for CONST_GITHUB_APP_INCIDENT_TOKEN_PERMISSIONS, not the permissions of the Service (#9554).
2026-12-16: Fact out of date: the step also reads Prometheus on TCP 9090 while a Sloth page alert fires, to count the events of its SLO window, and in mode `on` it reads from GitHub whether the repository of the alert is public (#10320).
2026-12-24: Fact out of date: with `roadmap.incident.issue_repo` set, the issues of the cluster alerts go to that repository. A run with signals then adds 1 search of the first repository of `service.repos` (#11281).
