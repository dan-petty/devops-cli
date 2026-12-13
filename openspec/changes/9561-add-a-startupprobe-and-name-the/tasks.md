# Tasks

## 1. Name the condition that opens the start gate

Kind: behavior. Reads: `src/devops_cli/server/service.py`, `src/devops_cli/k8s/lease.py`, `src/devops_cli/roadmap/shared_state.py`, `src/devops_cli/lang/en/messages.py`, `tests/server/test_service_start_gate.py`. Changes: `src/devops_cli/server/service.py`, `src/devops_cli/lang/en/messages.py`, `tests/server/test_service_start_gate.py`.
Adds: `start_gate_opened_by_sentinel`, `start_gate_opened_by_lease`, `_open_gate`
Deletes: `start_gate_opened`

- [ ] 1.1 Add one test for each condition to `tests/server/test_service_start_gate.py`. The sentinel test asserts one open line that holds `roadmap:v1:sentinel` and `EXISTS` and neither `roadmap-service-rows` nor `Lease`. The Lease test asserts one open line that holds `roadmap-service-rows` and says that the pod did not read the sentinel, with no `roadmap:v1:sentinel`.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_start_gate.py` fails on the base, because the one message of the base names the key and the Lease in either case and holds no `EXISTS`
- [ ] 1.2 Replace `start_gate_opened` with the two messages, and open the gate through `_open_gate(message)` at each condition. Each message starts with `The start gate of the Service opened, and the pod reports ready:`, and `start_gate_waits` and `start_gate_failed` do not change.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_start_gate.py tests/server/test_service_rows_lease.py tests/server/test_service_shared_state.py`
- [ ] 1.3 Run `uv run devops docs generate`, which writes no page for a log message, and confirm that no tracked page changes.
  - Verification: `$ uv run devops docs check`

## 2. Add the startup probe to the service container

Kind: other. Reads: `k8s/devops/roadmap-service/deployment.yaml`, `docs/guidelines/kubernetes.md`, `docs/SERVICE_PATTERNS.md`. Changes: `k8s/devops/roadmap-service/deployment.yaml`.

- [ ] 2.1 Add the `/healthz` startupProbe of port 8000 with `initialDelaySeconds: 12`, `periodSeconds: 2`, `failureThreshold: 15` and `timeoutSeconds: 1` above the `livenessProbe`, with a comment that names #9561 and the measured start of 10 seconds, and set `livenessProbe.initialDelaySeconds` to 0.
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 3. Documents

Kind: other. Changes: `docs/CLUSTER.md`.

- [ ] 3.1 Add the sentence "A missing sentinel right after a rollout means that nobody set up the store: the key never existed." to the `A missing sentinel` bullet of the `valkey-roadmap` section, after its first sentence.
  - Verification: `$ git grep -n "missing sentinel right after a rollout" -- docs/CLUSTER.md && uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, run `kubectl --context homelab-k3s -n devops get deploy roadmap-service -o jsonpath='{.spec.template.spec.containers[0].startupProbe.httpGet.path}{"|"}{.spec.template.spec.containers[0].startupProbe.httpGet.port}{"|"}{.spec.template.spec.containers[0].startupProbe.initialDelaySeconds}{"|"}{.spec.template.spec.containers[0].startupProbe.periodSeconds}{"|"}{.spec.template.spec.containers[0].startupProbe.failureThreshold}{"|"}{.spec.template.spec.containers[0].startupProbe.timeoutSeconds}{"|"}{.spec.template.spec.containers[0].livenessProbe.initialDelaySeconds}'` and post in one comment on #9561 that the command prints `/healthz|8000|12|2|15|1|0`.
- Pending an agent: at the next rollout, run the Loki query `{job="integrations/kubernetes/eventhandler"} |= "<new pod name>" |~ "Liveness probe failed|Startup probe failed"` over the time from the container start to 10 minutes after Ready, and run `kubectl --context homelab-k3s -n devops get pod <new pod name> -o jsonpath='{.status.containerStatuses[0].restartCount}'`. Post in the same comment that the query returns 0 lines and that the command prints `0`.
- Pending an agent: at the next rollout, run the Loki query `{namespace="devops"} |= "start gate of the Service opened"` and read the line of the new pod. Post in the same comment that the line names `roadmap-service-rows` or `roadmap:v1:sentinel`, and not both.
- The liveness timeout of 08:48:19Z on 2026-12-12 came from an event-loop stall during a burst of webhooks. #9422 covers it, and this change plans no work for it.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
