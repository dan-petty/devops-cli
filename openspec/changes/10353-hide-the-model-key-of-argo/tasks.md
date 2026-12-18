# Tasks

## 1. The Service reads the unit log, not the proxy log

Kind: behavior. Reads: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/models/k8s.py`, `tests/k8s/test_k8s_cluster_job_api.py`, `tests/support/fakes/kubernetes.py`. Changes: `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/models/k8s.py`, `tests/k8s/test_k8s_cluster_job_api.py`.

- [ ] 1.1 Add failing tests to `tests/k8s/test_k8s_cluster_job_api.py`. Build each pod with `pod(..., init_containers=("gateway-proxy",), sidecars=("gateway-proxy",))` and a running `gateway-proxy`. With a running `main`, and with a running `agent`, `log_tail` with `workflow=True` reads that container. With `main` ended with exit status 1 and the sidecar ended with exit status 137, `log_tail` reads `main` and `pod_end` gives exit status 1. With no container of the unit started, `log_tail` is empty and `pod_end` has no exit status.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py`
- [ ] 1.2 In `src/devops_cli/k8s/cluster_job_api.py`, make `_running_or_ended` and `_ended_by` leave out the sidecars of the pod as in design D5, with the restart-policy test of `src/devops_cli/models/k8s.py`. Correct the docstrings of `log_tail` and of the two functions.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py`
  - Verification: `$ uv run ruff check src/devops_cli/k8s tests/k8s/test_k8s_cluster_job_api.py`

## 2. The sidecar proxy, the two WorkflowTemplates and the admission policy

Kind: manifests. Reads: `k8s/devops/browser-relay/deployment.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`. Changes: `k8s/devops/configmap-gateway-proxy.yaml`, `k8s/devops/kustomization.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`.

- [ ] 2.1 Add ConfigMap `gateway-proxy` in `k8s/devops/configmap-gateway-proxy.yaml` with the key `nginx.conf.template` of design D2, and list the file in `k8s/devops/kustomization.yaml`.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 2.2 In `k8s/devops/workflowtemplate-roadmap-implement.yaml`, template `agent`: add the init container `gateway-proxy` of design D1 and the volumes `gateway-proxy` and `proxy-tmp`. Remove the `DEVOPS_CLI_AI_API_KEY` entry of the `agent` container and add `DEVOPS_CLI_AI_GATEWAY_URL=http://127.0.0.1:4100/v1` to it. Do the same in `k8s/devops/workflowtemplate-stage.yaml`: the sidecar is the first entry of `initContainers`, before `prepare`, and the `agent` container of the `containerSet` loses the key and gets the gateway URL. Write a comment that gives the reason of the sidecar, and correct the comment of `prepare` that says the gateway key is in `agent` only.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 2.3 Add the validation of design D4 to `roadmap-service-jobs`, after the WorkflowTemplate agent rule. Its message names the container `gateway-proxy` and the Secret. Keep the other `roadmap-*` templates admitted.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 3. The manifest tests

Kind: test-only edits. Reads: `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`, `k8s/devops/roadmap-service/admissionpolicy.yaml`. Changes: `tests/k8s/test_devops_jobs_llm_key.py`, `tests/k8s/test_k8s_cluster_job.py`.

- [ ] 3.1 In `test_workflowtemplate_roadmap_implement_manifest_contract` of `tests/k8s/test_k8s_cluster_job.py`, assert that the `gateway-proxy` init container of the `agent` template reads Secret `devops-jobs-llm-key` and that the `agent` container reads no Secret key. In `tests/k8s/test_devops_jobs_llm_key.py`, assert the same for both templates.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`
- [ ] 3.2 Add `test_admission_policy_permits_the_model_key_only_on_the_gateway_proxy_sidecar` to `tests/k8s/test_devops_jobs_llm_key.py`. Select the validation by the substring `gateway-proxy`, compile it with `celpy` as the other policy tests do, and assert that it admits the templates of `roadmap-implement`, `roadmap-stage` and `roadmap-alternatives`, and refuses a copy of the stage template with the key on `agent`, a copy with a `containerSet` container named `gateway-proxy` that holds the key, and a copy whose sidecar reads Secret `devops-cli`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_devops_jobs_llm_key.py`
  - Verification: `$ uv run ruff check tests/k8s/test_devops_jobs_llm_key.py tests/k8s/test_k8s_cluster_job.py`

## 4. The documents

Kind: documents. Reads: `SECURITY.md`, `docs/CLUSTER.md`, the two WorkflowTemplates. Changes: `SECURITY.md`, `docs/CLUSTER.md`.

- [ ] 4.1 Update the paragraph at `SECURITY.md:56` and the rule 6 row at `SECURITY.md:152`: the key of `roadmap-implement` and `roadmap-stage` sits in the `gateway-proxy` init container, no process of `agent` holds it, and a model command can still use it through `http://127.0.0.1:4100` (ADR 0061). Remove the statements that a command of those two agents can read the key and that #10353 tracks the hardening. Keep the text about the runner Job of CronJob `devops-cli-runner`.
- [ ] 4.2 Update the bullets of the stage template and of the implement template in `docs/CLUSTER.md`: the sidecar, its image, requests and limits, the new pod sums and the READY totals (`3/3` for `roadmap-implement`, `4/4` for `roadmap-stage`). Drop the sentence that a command of `agent` can read the model key from `/proc/1/environ`.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n "can read the model key from" docs/CLUSTER.md`

## 5. The test floor ignores the gateway URL variable

Kind: behavior. Reads: `tests/conftest.py`, `tests/ai/test_service_client_configured_urls.py`. Changes: `tests/conftest.py`, `tests/test_conftest_environment.py`.

The `agent` container of both templates now sets `DEVOPS_CLI_AI_GATEWAY_URL`, and its shell passes that variable to `pytest`. A setting variable wins over the config file, so `test_gateway_only_config_routes_all_calls_to_gateway` fails in that shell.

- [ ] 5.1 Add a failing test in `tests/test_conftest_environment.py`. It runs `pytest` in a subprocess on `tests/ai/test_service_client_configured_urls.py::test_gateway_only_config_routes_all_calls_to_gateway` with `DEVOPS_CLI_AI_GATEWAY_URL=http://127.0.0.1:4100/v1` in the environment, and asserts exit status 0.
  - Verification: `$ uv run pytest -n 0 tests/test_conftest_environment.py`
- [ ] 5.2 In `tests/conftest.py`, pop `DEVOPS_CLI_AI_GATEWAY_URL` at the top of the module, next to `DEVOPS_CLI_CONFIG`, with a comment that gives the reason, and delete it in the `isolate_devops_cli_config` fixture with `monkeypatch.delenv`.
  - Verification: `$ uv run pytest -n 0 tests/test_conftest_environment.py tests/ai/test_service_client_configured_urls.py`
  - Verification: `$ uv run ruff check tests/conftest.py tests/test_conftest_environment.py`

## 6. Integration checks

Kind: other. Changes: none.

- [ ] 6.1 Prove that the tests, the documents, the manifests and the change folder are valid.
  - Verification: `$ uv run pytest -n 4 tests/k8s`
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 10353-hide-the-model-key-of-argo --strict`

## Workflow follow-up

- The other 7 `roadmap-*` WorkflowTemplates keep the key on their container: the issue names only `roadmap-implement` and `roadmap-stage`.
- The runner Job of CronJob `devops-cli-runner` keeps the key on the `agent` container, whose process 1 is `tini`.
- Archive the change with `uv run devops openspec archive 10353-hide-the-model-key-of-argo` after every task is ticked and the checks pass.
- Pending an agent: after Application `devops` has synced the change, post the results of these checks in one comment on #10353. (1) `kubectl apply --dry-run=server` of both templates exits 0, and of a stage template copy with the key on `agent` fails. (2) `uv run devops prometheus query 'max by (row) (devops_cli_service_job_create_refused{job="roadmap-service",row=~"stage|implement"})'` shows 0. (3) On a running pod of a stage unit, `gateway-proxy` is started with 0 restarts, `/proc/1/environ` of `agent` holds no `DEVOPS_CLI_AI_API_KEY`, and a request that names another origin gets HTTP 400. (4) `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_stage_total{result="staged"}[1d]))'` is above 0, and the pod of a finished unit is `Succeeded`. (5) While a stage unit and an implement unit run, `uv run python -c 'import sys; from devops_cli.k8s.cluster_job_api import ClusterJobs; print(ClusterJobs().log_tail(sys.argv[1], 20, workflow=True))' <workflow name>` on the merged tree prints lines of `agent` or `main`, and no line of nginx.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
