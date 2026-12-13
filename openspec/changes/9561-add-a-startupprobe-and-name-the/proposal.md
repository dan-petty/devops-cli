# Proposal: #9561

## Why

Each start of a `roadmap-service` pod can send its first liveness probe before uvicorn listens, and the probe then fails with connection refused (#9561). Pod `xd2ns` of v0.338.2 started its container at 06:30:03Z on 2026-12-12, its first liveness probe failed at 06:30:08Z, and uvicorn listened at 06:30:09.39Z. The `livenessProbe` of `k8s/devops/roadmap-service/deployment.yaml` starts 5 seconds after the container start, and the container has no `startupProbe`. No restart follows, because `failureThreshold` is 3, but each rollout can write a false liveness Warning event. The line that the start gate logs names both conditions of the gate, so a live checker reads the next Lease log line to find which one opened it. The `valkey-roadmap` section of `docs/CLUSTER.md` also misses the sentence of acceptance criterion (d) of #9468: a missing sentinel right after a rollout means that nobody set up the store.

## What Changes

- **Startup probe.** Container `service` of `k8s/devops/roadmap-service/deployment.yaml` gets a `startupProbe` on `/healthz` port 8000 with `initialDelaySeconds: 12`, `periodSeconds: 2`, `failureThreshold: 15` and `timeoutSeconds: 1`, and its `livenessProbe` gets `initialDelaySeconds: 0`. The kubelet sends no liveness probe and no readiness probe before the first success of the startup probe. The first liveness probe then comes after the slowest measured start of 10 seconds with 2 seconds of margin, and a container that gives no startup success within about 42 seconds restarts.
- **Start gate line.** The start gate of a pod with a store logs one message for each condition that opens it, in place of the one message `start_gate_opened` (`src/devops_cli/lang/en/messages.py`). Both messages keep the prefix `The start gate of the Service opened`, so the live Loki query and the existing test find them. The Lease message names the Lease `roadmap-service-rows` and says that the pod did not read the sentinel. The sentinel message names `roadmap:v1:sentinel` and the `EXISTS` result of 1, and names no Lease.
- **Runbook sentence.** The `A missing sentinel` bullet of the `valkey-roadmap` section of `docs/CLUSTER.md` says that a missing sentinel right after a rollout means that nobody set up the store: the key never existed.

The change alters a manifest, a log message of the Service and a document, which a consumer observes, so it carries spec deltas. The owner refuses a pull request that changes only documents, so the sentence of `docs/CLUSTER.md` ships with the two fixes.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-deployment`: adds the requirement of the `/healthz` startup probe and the liveness delay of container `service`.
- `roadmap-state/store`: adds the requirement of the start-gate line that names the condition that opened the gate, and the requirement of the missing-sentinel sentence of `docs/CLUSTER.md`.

## Impact

- A start no longer writes a false liveness Warning event, because no liveness probe reaches a container that does not listen yet.
- A start whose gate ends with an error now restarts after the 15 failed startup probes instead of after 3 failed liveness probes: about 41 seconds instead of about 26 seconds.
- A live checker reads the condition from the start-gate line itself, and the query `{namespace="devops"} |= "start gate of the Service opened"` keeps its matches.
- The change touches 3 files, which the tasks name: the manifest, the Service code with its message catalog, and the runbook. So no metric, alert, NetworkPolicy, admission policy, Role, Secret or sync wave changes. The admission policy `k8s/devops/roadmap-service/admissionpolicy.yaml:134` forbids probes on the containers of a runner Job, so those containers keep none.
- The failure that is not in scope stays out: the liveness timeout of 08:48:19Z on `xd2ns` came from an event-loop stall during a burst of webhooks, and #9422 covers it.

## Feasibility

- The premise of the probes is confirmed in this tree. `git show origin/main:k8s/devops/roadmap-service/deployment.yaml | sed -n '206,220p'` prints a `livenessProbe` on `/healthz` port 8000 with `initialDelaySeconds: 5` and `periodSeconds: 10`, a `readinessProbe` on `/readyz` port 8000 with the same delay and period, and no `startupProbe`. The container list holds one container, `service`, so it is `containers[0]`.
- The premise of the log line is confirmed in this tree. `src/devops_cli/server/service.py:1032` logs `MESSAGES.serve.start_gate_opened.format(lease=lease.name)` for both conditions, and the text at `src/devops_cli/lang/en/messages.py:2731` names `roadmap:v1:sentinel` and the Lease in one sentence.
- The premise of the documents is confirmed in this tree. `git grep -n "right after a rollout" -- docs/CLUSTER.md` prints nothing, and `git grep -n "right after a rollout" -- k8s` prints the row of `ValkeyRoadmapSentinelMissing` in `k8s/README.md:256` and its description in `k8s/devops/monitoring/prometheus-rules-values.yaml:1244`, which give the sentence.
- The values of the probe are the ones that the issue asks for. `docs/guidelines/kubernetes.md:85` says that a container with a slow start gets a startup probe and not a long initial delay of its liveness probe, and RL2 of `docs/SERVICE_PATTERNS.md` asks for the same. ADR 0068 rejects a `startupProbe` that acts as the start gate on the sentinel (`docs/adr/0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md:32`), not a `/healthz` probe that holds the liveness probe: the pod gives `/healthz` 200 while the gate waits, as `tests/server/test_service_start_gate.py:118` shows.
- The validators of the change pass on the base of this plan: `uv run devops k8s lint k8s/devops` (kubectl v1.37.4, kustomize v5.8.1), `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run devops docs check` each exit 0.
- The live numbers of 6.4 seconds to listen and 10 seconds to Ready are the measurements of the follow-up live check of PR #9495, which the body of #9561 cites. This run cannot read them again, because `kubectl config get-contexts` lists no context. The live Deployment, the probe events of the new pod and the restart count are post-merge checks, which the tasks name.

## Existing Tool Considered

- The Kubernetes `startupProbe` is the open, maintained tool of this need, and the kubelet runs it. The upstream page "Configure Liveness, Readiness and Startup Probes" gives that the liveness and readiness probes start only after the startup probe succeeds, and that the kubelet restarts the container after `failureThreshold` failed startup probes. `kubeconform` (`.pre-commit-config.yaml:340`) and kube-linter (`uv run devops k8s lint k8s/devops`) validate the rendered manifest and change no value.
- No tool covers the other two edits, because both are specific to this project: the alternatives check of 2026-12-12 gives the verdict `none` and names no tool for the split of the start-gate line or for the runbook sentence. The change writes two messages of about 2 lines each and one sentence of `docs/CLUSTER.md`, with 2 tests: about 20k tokens to build, keep and fix until the tests and the sentence match, and about 1 hour of agent time.
- Deleted: `MESSAGES.serve.start_gate_opened`, which the two messages replace. No other internal code is deleted, because the change adds no code path.
