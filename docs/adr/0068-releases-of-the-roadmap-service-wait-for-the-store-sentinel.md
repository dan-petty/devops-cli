---
status: deprecated
date: 2026-12-12
decision-makers: [owner]
issue: 9468
amends: ["0047"]
body-hash: e48cc55a3384f4bca09080ddc6ff28ba52cef9e86fb7bfa5b960a6063c90d0fe
---

# Releases of the roadmap Service wait for the store sentinel

## Context and Problem Statement

[ADR 0047](0047-valkey-keys-are-coordination-keys-or-cache-keys.md) rule 8 makes each coordination key fail closed when `roadmap:v1:sentinel` is missing from `valkey-roadmap`. No code writes the sentinel at a start, because a write at each start would hide the loss of a halt. On 2026-12-11, Argo CD rolled a release that reads the sentinel onto a store where nobody had written it. Each round of the Service failed closed for 18 hours (#9468). A step in a pull request body was the only guard.

`ServiceManager.start` set the pod ready before the pod took the Lease `roadmap-service-rows`, and only the Lease holder read the sentinel. So the new pod of a surge release passed `/readyz`, and the old pod got SIGTERM. A readiness check that fails while the sentinel is missing stops the webhook router of the single replica when no old pod runs, and ADR 0047 keeps the router up during an outage of the store.

## Decision Drivers

- A release must not replace a working pod with a pod that cannot read the sentinel.
- The router of the Service keeps its deliveries.
- No code writes the sentinel at a start (ADR 0047 rule 8).
- Use the open tools of the cluster: the Deployment `RollingUpdate` with readiness, and the Kubernetes Lease.
- Few moving parts: no new manifest, credential, sync wave or change of a security check.

## Considered Options

- **A start gate in the readiness of the pod**: chosen.
- **An Argo CD Sync hook Job after wave 0**: rejected, because wave 0 is then not the last wave, so the sync waits for the health of each object of wave 0, and the app `devops` was Degraded in 28% of 14 days.
- **A `/readyz` that shows `round_hold`**: rejected, because the pod was ready before it took the Lease.
- **A `/readyz` that fails while the sentinel is missing**: rejected, because it stops the router of the single replica when no old pod runs.
- **A `startupProbe` or a crash at start**: rejected, because the kubelet restarts the container, and no pod takes the webhooks when no old pod runs.
- **A PreSync hook**: rejected, because it reads the old ConfigMap, holds the whole app, and deadlocks a new cluster.
- **A sentinel write at each start**: rejected, because ADR 0047 rule 8 forbids it.
- **Argo Rollouts analysis**: rejected, because the cluster does not run Argo Rollouts.
- **A hold of the Job templates of the release**: deferred until the owner asks for it and a release of the Service waits for no object of wave 0.

## Decision Outcome

Chosen option: "A start gate in the readiness of the pod", because the standard rolling update and the existing Lease hold a surge release with no new manifest, credential or sync wave.

- A pod of the roadmap Service with a store and a Lease reports ready only after `EXISTS roadmap:v1:sentinel` gives 1 as its own user `router`, or after it holds the Lease `roadmap-service-rows`. Until then it reads again each 5 seconds.
- In a surge release (`maxSurge: 1`, `maxUnavailable: 0`) the old pod holds the Lease. So a new pod that cannot read the sentinel stays unready, and Kubernetes keeps the old pod. The rollout completes by itself when the store answers with the sentinel.
- The gate holds a release in 2 cases. (1) The sentinel is missing or the store does not answer: the running release, v0.328.0 or later, also fails closed, `ValkeyRoadmapSentinelMissing` or `ValkeyRoadmapDown` fires, and the gate also holds a release that fixes the Service. (2) A fault of the new release, such as a wrong setting or a refused user: the old pod keeps its rounds.
- The gate opens one time only. A later loss of the store does not make the pod unready, so the router still accepts deliveries (ADR 0047).
- A pod with no store setting or no Lease reports ready at once.
- Only a step that the owner names writes the sentinel, with `devops k8s valkey-roadmap-check --init-sentinel`.

### Consequences

- Good, because a new pod that cannot read the sentinel keeps the old pod, its Lease, its rounds and its webhooks.
- Good, because the gate holds each rollout of Deployment `roadmap-service`, also from `devops k8s deploy-stack` or a selective sync, and needs no manual sync after the sentinel write.
- Good, because the gate does not break RL4 of `docs/SERVICE_PATTERNS.md`: `KubeDeploymentRolloutStuck`, `KubePodNotReady` and `ValkeyRoadmapSentinelMissing` report the unmet live precondition.
- Bad, because a missing sentinel or an outage of `valkey-roadmap` also holds a release that fixes the Service, until the store answers with its sentinel.
- Bad, because a pod that starts with no Lease holder (a new store, a drain, an eviction, a scale from 0, or an old pod that stops for longer than the Lease time) takes the Lease and reports ready, and its rounds fail closed until the sentinel write.
- Neutral, because the gate does not hold the CronJob templates or the ConfigMaps of the release, and a Job of a new template exits 75 when the sentinel is missing.
- Neutral, because a held release keeps 2 Service pods on the node of the home volume until the store answers.

### Confirmation

`tests/server/test_service_start_gate.py` holds a standby pod with no Lease on a store with no sentinel unready. `tests/valkey/test_roadmap_state_acl_contract.py` proves on the record of a real `valkey-server` that `router` writes and reads the sentinel. At the next release, an agent reads the ReplicaSets of `roadmap-service`.

## More Information

- [ADR 0047](0047-valkey-keys-are-coordination-keys-or-cache-keys.md) rule 8 stays in force at run time. This record adds a rule at release time: a new pod of a surge release reports ready only after it reads the sentinel or holds the Lease.
- [docs/CLUSTER.md](../CLUSTER.md), section `valkey-roadmap`, gives the start gate, its limits and the steps of a missing sentinel.
- Issues `#9468`, `#9483`, `#4563`.

## Status History

2026-12-12: Amends ADR 0047, sections Rules of the shared state and Consequences (#9468).
2026-12-24: Fact out of date: sections Decision Outcome and Consequences, the alert `ValkeyRoadmapSentinelMissing` went, because no process wrote its series. No alert tells of a missing sentinel; `KubeDeploymentRolloutStuck` and `KubePodNotReady` still tell of a rollout that the gate holds (#11126).
2026-12-26: Fact out of date: the start gate, its alert and `tests/server/test_service_start_gate.py` are retired: the router runs no rows, and each sweep reads the sentinel (#11135).
2026-12-26: Deprecated: the start gate was the only decision, and no record replaces it. The router runs no rows, so a release has no rows to protect (#11135).
