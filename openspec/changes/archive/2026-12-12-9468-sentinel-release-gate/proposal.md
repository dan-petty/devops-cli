# Proposal: #9468

## Why

Pull request #9397 made each round of the roadmap Service fail closed when `roadmap:v1:sentinel` is missing from `valkey-roadmap` (`SharedState.round_hold`, `src/devops_cli/roadmap/shared_state.py`). No code writes the sentinel at a start (ADR 0047 rule 8). The only writer is `devops k8s valkey-roadmap-check --init-sentinel`, and only a step in the body of #9397 asked for it before the rollout. Renovate rolled v0.331.0 at 04:25Z on 2026-12-11, and each round failed closed for 18 hours (#9468).

`ServiceManager.start` set the pod ready before it took the Lease `roadmap-service-rows`, and only the Lease holder read the sentinel. So the new pod passed `/readyz`, and the rolling update stopped the old pod.

The runbook command could not do the write either. As the ACL user `router`, the shared-window row stopped on `NOPERM` for `KEYS` before the sentinel row ran. On a workstation, the command exited 75, because the workstation names no `roadmap.state.url`. It gave the `router` client as the sweep client, so its acl row could not pass, and `router` may not run `CONFIG GET`. Its test used the default user of fakeredis, not the ACL users of `ROADMAP_STATE_VALKEY_ACL_TEMPLATE`.

The living specs `roadmap-state/store` and `llm-valkey` also tell an agent to put an ACL password of a store on a command line (#9483).

## What Changes

- **Start gate.** A pod of the Service with a store and a Lease reports ready only after `EXISTS roadmap:v1:sentinel` gives 1 as its own user, or after it holds the Lease. It reads again each 5 seconds (`CONST_SERVICE_START_GATE_RETRY_SECONDS`). In a surge release the old pod holds the Lease, so a new pod that cannot read the sentinel stays unready, and the rolling update keeps the old pod. The gate opens one time only. A pod with no store or no Lease reports ready at once.
- **Check command.** `devops k8s valkey-roadmap-check` gets `--in-cluster` and `--only <row>`. The sentinel row runs first, and each row catches its own error. The command exits 0, 75 when the store did not answer, or 1. The acl row uses its own `sweep` client and asserts that `sweep` may not write a delivery mark or the sentinel. The appendonly row reads as `metrics`. The shared-window row deletes the exact keys of its probe through the new `RequestWindows.clear` and sends no `KEYS`. On a workstation, the command probes the perimeter and runs the rows of the store in a Job of a new suspended CronJob `valkey-roadmap-check`, through `execute_job`. Two new credentials, `roadmap.state.sweep_password` and `roadmap.state.metrics_password`, give the Job the passwords, and `roadmap_state_client_as` connects as a named user.
- **Tests of the ACL.** A new record of a real `valkey-server` 9.2.1 that loads the ACL template proves what each user may do, also that the sentinel row with `--init-sentinel` as `router` leaves `EXISTS roadmap:v1:sentinel` at 1. The record keeps the SHA-256 of the template. `test_record_valkey_runs` records it under `uv run pytest -m record`, and the network floor lets a test with the `record` mark reach a loopback port that another process binds.
- **Documents.** ADR 0068 amends ADR 0047. The text of `ValkeyRoadmapSentinelMissing`, `k8s/README.md`, `docs/CLUSTER.md` and `docs/SERVICE_PATTERNS.md` give the start gate, the cases of a missing sentinel, the read of the AOF and the probe pod, Job and keys of the check. The store and `llm-valkey` scenarios put no password in argv (#9483).

A readiness rule, a command with its options and messages, and a manifest change, which a consumer observes, so the change carries spec deltas. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-state/store`: adds the start gate and the check command, and changes 3 scenarios that put a password on a command line.
- `llm-valkey`: changes 1 scenario that puts a password on a command line.

## Impact

- A missing sentinel or an outage of `valkey-roadmap` holds a surge release of the Service until the store answers with its sentinel. `KubeDeploymentRolloutStuck` and `KubePodNotReady` report the hold, and the rollout then completes by itself.
- A pod that starts with no Lease holder (a new store, a drain, an eviction, a scale from 0) takes the Lease and reports ready, and its rounds fail closed until the owner-named sentinel write.
- The gate does not hold the CronJob templates or the ConfigMaps of the release.
- No ACL line, no Secret key, no admission policy, no Role, no NetworkPolicy and no sync wave change. All 3 keys that the new CronJob reads exist in Secret `valkey-roadmap-auth`.

## Feasibility

- The router ACL holds `~roadmap:v1:sentinel +@all -@dangerous` (`src/devops_cli/k8s/cluster_secrets.py`), so the Service pod reads the sentinel with its own user. The record `tests/fixtures/valkey/recorded_acl_exchanges.json` shows `EXISTS roadmap:v1:sentinel` -> `:1` as `router` and as `sweep`, and `NOPERM` for `KEYS` and `CONFIG GET` as `router`.
- `LeaseHolder.held` (`src/devops_cli/k8s/lease.py`) tells whether this pod holds the Lease. The live Deployment `roadmap-service` has `progressDeadlineSeconds: 600`, and the live rules `KubeDeploymentRolloutStuck` and `KubePodNotReady` exist.

## Existing Tool Considered

- The Deployment `RollingUpdate` (`maxSurge: 1`, `maxUnavailable: 0`) with the readiness probe keeps the old pod. The Kubernetes Lease of the rows tells whether an old pod runs. kube-state-metrics and the kubernetes-mixin alerts report a held rollout. `limits` `MovingWindowRateLimiter.clear` deletes the exact window keys. `execute_job` and the suspended-CronJob template run the check in the cluster. The ADR 0056 record and replay of a real `valkey-server` test the ACL.
- Rejected: an Argo CD Sync hook Job after wave 0 (the sync then waits for the health of each object of wave 0, and the app `devops` was Degraded in 28% of 14 days), Argo Rollouts (not installed), an Argo Workflows template (a second command path), and a fakeredis ACL test (fakeredis refuses the `%R~` read of `sweep` and admits `KEYS` of `router`).
- Built: the gate coroutine, about 60 lines of Python, and the check command, about 250 lines, with their tests: about 400k tokens and 8 hours of agent time.
- Deleted: the `KEYS` call and the shared router-as-sweep client of the check, and `run_valkey_roadmap_checks` with its callables.
