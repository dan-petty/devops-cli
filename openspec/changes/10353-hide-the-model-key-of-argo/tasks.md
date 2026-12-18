# Tasks

## 1. The sidecar proxy, the two WorkflowTemplates and the admission policy

Kind: manifests. Reads: `k8s/devops/browser-relay/deployment.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`. Changes: `k8s/devops/configmap-gateway-proxy.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`.

- [ ] 1.1 Add ConfigMap `gateway-proxy` in `k8s/devops/configmap-gateway-proxy.yaml` with the key `nginx.conf.template` of design D2, and list the file in `k8s/devops/kustomization.yaml`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 1.2 In `k8s/devops/workflowtemplate-roadmap-implement.yaml`, template `agent`: add the init container `gateway-proxy` of design D1 and the volumes `gateway-proxy` and `proxy-tmp`. Remove the `DEVOPS_CLI_AI_API_KEY` entry of the `agent` container and add `DEVOPS_CLI_AI_GATEWAY_URL=http://127.0.0.1:4100/v1` to it. Do the same in `k8s/devops/workflowtemplate-stage.yaml`: the sidecar is the first entry of `initContainers`, before `prepare`, and the `agent` container of the `containerSet` loses the key and gets the gateway URL. Write a comment that gives the reason of the sidecar, and correct the comment of `prepare` that says the gateway key is in `agent` only.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 1.3 Add the validation of design D4 to `roadmap-service-jobs`, after the WorkflowTemplate agent rule. Its message names the container `gateway-proxy` and the Secret. Keep the other `roadmap-*` templates admitted.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. The manifest tests

Kind: test-only edits. Reads: `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`, `k8s/devops/roadmap-service/admissionpolicy.yaml`. Changes: `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`.

- [ ] 2.1 In `test_workflowtemplate_roadmap_implement_manifest_contract` of `tests/k8s/test_k8s_cluster_job.py`, assert that the `gateway-proxy` init container of the `agent` template reads Secret `devops-jobs-llm-key` and that the `agent` container reads no Secret key. In `tests/k8s/test_devops_jobs_llm_key.py`, assert the same for both templates.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`
- [ ] 2.2 Add `test_admission_policy_permits_the_model_key_only_on_the_gateway_proxy_sidecar` to `tests/k8s/test_devops_jobs_llm_key.py`. Select the validation by the substring `gateway-proxy`, compile it with `celpy` as the other policy tests do, and assert that it admits the templates of `roadmap-implement`, `roadmap-stage` and `roadmap-alternatives`, and refuses a copy of the stage template with the key on `agent`, a copy with a `containerSet` container named `gateway-proxy` that holds the key, and a copy whose sidecar reads Secret `devops-cli`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py`
  - Verification: `$ uv run ruff check tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`

## 3. The documents

Kind: documents. Reads: `SECURITY.md`, `docs/CLUSTER.md`, the two WorkflowTemplates. Changes: `SECURITY.md`, `docs/CLUSTER.md`.

- [ ] 3.1 Update the paragraph at `SECURITY.md:56` and the rule 6 row at `SECURITY.md:152`: the key of `roadmap-implement` and `roadmap-stage` sits in the `gateway-proxy` init container, no process of `agent` holds it, and a model command can still use it through `http://127.0.0.1:4100` (ADR 0061). Remove the statements that a command of those two agents can read the key and that #10353 tracks the hardening. Keep the text about the runner Job of CronJob `devops-cli-runner`.
- [ ] 3.2 Update the bullets of the stage template and of the implement template in `docs/CLUSTER.md`: the sidecar, its image, requests and limits, the new pod sums and the READY totals (`3/3` for `roadmap-implement`, `4/4` for `roadmap-stage`). Drop the sentence that a command of `agent` can read the model key from `/proc/1/environ`.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n "can read the model key from" docs/CLUSTER.md`

## 4. Integration checks

Kind: other. Changes: none.

- [ ] 4.1 Prove that the tests, the documents, the manifests and the change folder are valid.
  - Verification: `$ uv run pytest -n 4 tests/k8s`
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 10353-hide-the-model-key-of-argo --strict`

## Workflow follow-up

- The other 7 `roadmap-*` WorkflowTemplates keep the key on their container: the issue names only `roadmap-implement` and `roadmap-stage`.
- The runner Job of CronJob `devops-cli-runner` keeps the key on the `agent` container, whose process 1 is `tini`.
- Archive the change with `uv run devops openspec archive 10353-hide-the-model-key-of-argo` after every task is ticked and the checks pass.
- Pending an agent: after Application `devops` has synced the change, post the results of these checks in one comment on #10353. (1) `kubectl apply --dry-run=server` of both templates exits 0, and of a stage template copy with the key on `agent` fails. (2) `uv run devops prometheus query 'max by (row) (devops_cli_service_job_create_refused{job="roadmap-service",row=~"stage|implement"})'` shows 0. (3) On a running pod of a stage unit, `gateway-proxy` is started with 0 restarts, `/proc/1/environ` of `agent` holds no `DEVOPS_CLI_AI_API_KEY`, and a request that names another origin gets HTTP 400. (4) `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_stage_total{result="staged"}[1d]))'` is above 0, and the pod of a finished unit is `Succeeded`.
