# Hide the model key from the commands of the two Argo agents

## Why

Argo starts each main container of a `container` or `containerSet` template with `argoexec emissary` as process 1. That process holds every variable of the container and stays readable to the same user (`docs/CLUSTER.md:106`). The agent phase clears the dumpable flag of its own process only (`src/devops_cli/core/process_hardening.py:19-21`). So a model command of `agent` can read `DEVOPS_CLI_AI_API_KEY` from `/proc/1/environ`, although the shell of the agent gets no such variable.

`SECURITY.md:56` and `SECURITY.md:152` record the exposure of the `agent` container of WorkflowTemplates `roadmap-implement` and `roadmap-stage`. ADR 0061 accepts that a model command can send the model key, no key has leaked, and the owner ranks #10353 P2-Medium. This change moves the key of those two templates to a loopback sidecar of the same pod, so no process of the agent container holds it.

## What Changes

- The `agent` pod of `roadmap-implement` and of `roadmap-stage` gets the native sidecar `gateway-proxy` (an init container with `restartPolicy: Always`). It runs nginx from the image that `k8s/devops/browser-relay/deployment.yaml` pins, listens on `127.0.0.1:4100`, forwards to the LLM gateway only, and sets `Authorization: Bearer <key>` in place of the header of the client.
- A new ConfigMap `gateway-proxy` (`k8s/devops/configmap-gateway-proxy.yaml`) holds the nginx configuration template.
- The `agent` container of both templates holds no `DEVOPS_CLI_AI_API_KEY` and sets `DEVOPS_CLI_AI_GATEWAY_URL=http://127.0.0.1:4100/v1`.
- ValidatingAdmissionPolicy `roadmap-service-jobs` admits the model key in those two templates only on the `gateway-proxy` init container, from Secret `devops-jobs-llm-key`, key `api-key`.
- `SECURITY.md`, `docs/CLUSTER.md` and the manifest tests state the new placement of the key.
- The log and the end that the Service reads from a unit pod come from the containers of the unit, never from a sidecar (`src/devops_cli/k8s/cluster_job_api.py`). Without this change, the running proxy is the first running container of the pod, so the Service would read the nginx log as the log of the unit.
- The AI client does not change. The acceptance criterion of #10353 that the AI client sends no `Authorization` header is replaced: the client can send its placeholder `api-key-not-set`, and the proxy overwrites the header.
- The other 7 `roadmap-*` WorkflowTemplates keep the key on their container: the issue names only `roadmap-implement` and `roadmap-stage`.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `ai-gateway-loopback-proxy`: the loopback proxy that holds the model key of an agent pod, the manifest and admission-policy limits of the two WorkflowTemplates, and the rule that the Service reads the unit log, not the proxy log.

### Modified Capabilities

None.

## Impact

- Manifests: `k8s/devops/configmap-gateway-proxy.yaml` (new), `k8s/devops/kustomization.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- Source: `src/devops_cli/k8s/cluster_job_api.py`. `log_tail` and `pod_end` leave out the sidecars of a pod. The stall deadline, the failure class and the reports of a unit read through them.
- Tests: `tests/k8s/test_k8s_cluster_job_api.py`, `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`.
- Test floor: `tests/conftest.py`, `tests/test_conftest_environment.py` (task group 5).
- Documents: `SECURITY.md`, `docs/CLUSTER.md`.
- No new dependency: the repository already runs the nginx image.
- Each of the two pods gets one more container. Its READY total goes from `2/2` to `3/3` for `roadmap-implement` and from `3/3` to `4/4` for `roadmap-stage`, because Argo adds its `wait` container to each pod.

## Feasibility

The premise holds: a command of `agent` can read the model key from `/proc/1/environ` of the Argo executor.

- `src/devops_cli/core/process_hardening.py:19-21`, `docs/CLUSTER.md:106`, `SECURITY.md:56` and `SECURITY.md:152` record it, and both `agent` containers read the key (`k8s/devops/workflowtemplate-roadmap-implement.yaml:272-276`, `k8s/devops/workflowtemplate-stage.yaml:276-280`).

Checks of the plan run:

- nginx `1.31.11-alpine`, with the configuration of the design, run by podman as uid 10001 with a read-only root: a `POST` with `Authorization: Bearer client-value` reached a stub upstream with the one header of the proxy key; a streamed reply of 3 s gave its first byte after 8 ms; the targets `http://other.example/v1` and `@other.example/v1` got HTTP 400; `nc -z 127.0.0.1 <port>` exited 0; the log held no key value.
- The two templates with the sidecar pass `argo-lint`, `kubeconform`, `devops k8s lint k8s/devops` and `kubectl apply --dry-run=server` (server `v1.37.4+k3s1`), and the server keeps `restartPolicy: Always` on the init container.
- With those templates, `uv run pytest` of `tests/k8s` and of the other test modules that name the templates gave 1319 passed and 1 failed. The failure is the key assertion that task 3.1 moves.
- The census of the key: `DEVOPS_CLI_AI_API_KEY` is in 13 WorkflowTemplate files and 15 templates, of which 9 files are `roadmap-*`. This change restricts 2 of them and leaves the other 7 (`roadmap-alternatives`, `roadmap-brain`, `roadmap-docs`, `roadmap-intake` with 2 templates, `roadmap-resolve`, `roadmap-split`, `roadmap-usage-errors`).

- `_running_or_ended` (`src/devops_cli/k8s/cluster_job_api.py`) reads the init container statuses first and skips only `init` and `wait`. For a pod shape with a running sidecar `gateway-proxy` beside a running `main`, and beside a running `agent`, it returns `gateway-proxy`. So the change needs the source task.

Not proven before the merge: the behavior of the Argo controller (`v4.1.7`) with the sidecar. The design records the live check.

**Premise verdict:** holds

## Existing Tool Considered

nginx (`https://nginx.org`, BSD-2-Clause) covers the proxy: a fixed upstream, a request header that replaces the header of the client, streamed replies and a loopback listener. The repository already pins its image for `browser-relay`, so the change uses it and writes no proxy code. LiteLLM (`https://deps.dev/pypi/litellm`), the tool of the alternatives check of 2026-12-16, covers only a part: a virtual key stays readable in the agent container. The change deletes no internal code.
