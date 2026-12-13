# Spec Delta

## ADDED Requirements

### Requirement: The service container holds the liveness probe until the server listens

Container `service` of `deployment/roadmap-service` SHALL define a `startupProbe` on `/healthz` port 8000 with `initialDelaySeconds: 12`, `periodSeconds: 2`, `failureThreshold: 15` and `timeoutSeconds: 1`, and SHALL set `livenessProbe.initialDelaySeconds` to 0. The kubelet then holds the liveness probe and the readiness probe until the first success of the startup probe.

#### Scenario: The rendered manifest validates

- **WHEN** an agent runs `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files`
- **THEN** both commands exit 0

#### Scenario: The live probes of the Deployment

- **WHEN** an agent runs `kubectl --context homelab-k3s -n devops get deploy roadmap-service -o jsonpath='{.spec.template.spec.containers[0].startupProbe.httpGet.path}{"|"}{.spec.template.spec.containers[0].startupProbe.httpGet.port}{"|"}{.spec.template.spec.containers[0].startupProbe.initialDelaySeconds}{"|"}{.spec.template.spec.containers[0].startupProbe.periodSeconds}{"|"}{.spec.template.spec.containers[0].startupProbe.failureThreshold}{"|"}{.spec.template.spec.containers[0].startupProbe.timeoutSeconds}{"|"}{.spec.template.spec.containers[0].livenessProbe.initialDelaySeconds}'`
- **THEN** the command prints `/healthz|8000|12|2|15|1|0`

#### Scenario: The new pod of the next rollout

- **WHEN** an agent reads the Kubernetes events of the new pod with the Loki query `{job="integrations/kubernetes/eventhandler"} |= "<new pod name>" |~ "Liveness probe failed|Startup probe failed"` over the time from the container start to 10 minutes after Ready, and reads `kubectl --context homelab-k3s -n devops get pod <new pod name> -o jsonpath='{.status.containerStatuses[0].restartCount}'`
- **THEN** the query returns 0 lines, and the command prints `0`
