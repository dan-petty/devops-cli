# Tasks

## 1. Let a Job and its pod carry extra labels

Kind: behavior. Reads: `src/devops_cli/commands/k8s/cluster_jobs.py`, `src/devops_cli/k8s/cluster_job.py`, `tests/commands/k8s/test_k8s_run_job.py`, `tests/support/fakes/cluster_jobs.py`, `tests/commands/k8s/test_k8s.py`. Changes: `src/devops_cli/commands/k8s/cluster_jobs.py`, `tests/commands/k8s/test_k8s_run_job.py`.

- [ ] 1.1 Add a failing case in `tests/commands/k8s/test_k8s_run_job.py` for the extra labels that `execute_job` puts on the Job and on its pod
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s_run_job.py` fails on the base
- [ ] 1.2 Add the keyword-only parameter `labels: Mapping[str, str] | None = None` to `execute_job` and to `dry_run_job` in `src/devops_cli/commands/k8s/cluster_jobs.py`. Merge it over the labels of `_repo_labels` for `build_job` and `_job_preview`, and keep the running-Job guard on the repository labels alone. Write the failing case first, with the fake of `tests/support/fakes/cluster_jobs.py`
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s_run_job.py` passes

## 2. Run the browser checks in an in-cluster Job

Kind: behavior. Reads: `src/devops_cli/k8s/browser_check.py`, `src/devops_cli/commands/k8s/browser_check.py`, `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/commands/k8s/cluster_jobs.py`, `src/devops_cli/lang/en/help.py`, `tests/k8s/test_browser_check.py`, `tests/commands/k8s/test_k8s.py`, `tests/lang/test_language_catalogs.py`, `tests/commands/test_gh_cmd.py`. Changes: `src/devops_cli/k8s/browser_check.py`, `src/devops_cli/commands/k8s/browser_check.py`, `src/devops_cli/lang/en/help.py`, `tests/k8s/test_browser_check.py`.
Adds: `BROWSER_CLIENT_LABEL`, `BROWSER_CLIENT_LABEL_VALUE`, `PROBE_POD_PREFIX`, `in_cluster_server`, `label_probe_labels`, `label_probe_target`, `plan_label_probe`

- [ ] 2.1 Add a failing case in `tests/k8s/test_browser_check.py` for the plan that names the check Job and the label probe pod, and update the case `test_the_plan_lists_the_forward_and_each_check_and_connects_to_nothing`, which the new plan breaks
  - Verification: `$ uv run devops ci test tests/k8s/test_browser_check.py` fails on the base
- [ ] 2.2 In `src/devops_cli/k8s/browser_check.py` add `in_cluster_server()`, `label_probe_target()`, `label_probe_labels()`, `plan_label_probe()`, `BROWSER_CLIENT_LABEL`, `BROWSER_CLIENT_LABEL_VALUE` and `PROBE_POD_PREFIX`, and drop `HEALTH_PATH`, `plan_check` and the `forward_argv` import, which then has no user. In `src/devops_cli/commands/k8s/browser_check.py` drop `--local-port` and the port-forward, create the check Job with `execute_job` and the extra label `browser-client: "true"` on the args `k8s browser-check --in-cluster`, follow it, run the label probe with `probe_from_pod`, and add `--in-cluster`, which runs `run_checks(in_cluster_server())` and exits 1 on a failed check. In `src/devops_cli/lang/en/help.py` replace `browser_check_local_port` with `browser_check_in_cluster`
  - Verification: `$ uv run devops ci test tests/k8s/test_browser_check.py` passes

## 3. Test the browser-check command

Kind: other. Reads: `src/devops_cli/commands/k8s/browser_check.py`, `tests/commands/k8s/test_k8s_searxng_check.py`, `src/devops_cli/k8s/service_probe.py`. Changes: `tests/commands/k8s/test_k8s_browser_check.py` (new).

- [ ] 3.1 Add `tests/commands/k8s/test_k8s_browser_check.py` with the kubectl call helpers of `tests/commands/k8s/test_k8s_searxng_check.py`, and write the cases `test_the_check_job_carries_the_browser_client_label`, `test_the_dry_run_lists_the_job_and_the_probe_and_sends_nothing`, `test_the_unlabeled_probe_that_connects_exits_one`, `test_the_in_cluster_mode_loads_the_browser_service` and `test_the_removed_local_port_option_exits_two`
  - Verification: `$ uv run devops ci test tests/commands/k8s/test_k8s_browser_check.py` passes

## 4. Drop the browser-check local port default

Kind: other. Reads: `src/devops_cli/config/defaults.py`. Changes: `src/devops_cli/config/defaults.py`.

- [ ] 4.1 Delete `DEFAULT_BROWSER_CHECK_LOCAL_PORT` and its comment block from `src/devops_cli/config/defaults.py`: no module imports it after the option goes away
  - Verification: `$ ! git grep -n DEFAULT_BROWSER_CHECK_LOCAL_PORT src/ tests/` passes

## 5. Admit the check pods to the browser Service

Kind: other. Reads: `k8s/devops/networkpolicy-research.yaml`, `k8s/devops/mcp-server/networkpolicy-client.yaml`, `tests/commands/k8s/test_k8s_devops_stack.py`. Changes: `k8s/devops/networkpolicy-research.yaml`, `tests/commands/k8s/test_k8s_devops_stack.py`.

- [ ] 5.1 Add the NetworkPolicy `browser-check-client` to `k8s/devops/networkpolicy-research.yaml`: its pod selector takes the label `app.kubernetes.io/name: devops-cli-job`, and its egress admits TCP 3000 to namespace `research`. Follow the shape of `k8s/devops/mcp-server/networkpolicy-client.yaml`, keep one policy type, and replace the comment that says a Job pod cannot use the browser
  - Verification: `$ uv run devops ci --check --only kube-linter` passes

## 6. Document the in-cluster browser check

Kind: other. Reads: `docs/CLUSTER.md`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `k8s/README.md`. Changes: `docs/CLUSTER.md`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `k8s/README.md`.

- [ ] 6.1 State the check Job, the label probe, the egress policy and the removed `--local-port` option in the Access and The check sections of `docs/CLUSTER.md`, name the new egress rule in `k8s/README.md`, and regenerate `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md` with `uv run devops docs generate`
  - Verification: `$ uv run devops ci docs` passes
- [ ] 6.2 Edit `docs/CLUSTER.md` and `k8s/README.md`, and regenerate `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md` with `uv run devops docs generate`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Pending person: `devops k8s browser-check` exits 0 on the cluster with the browser pod under gVisor., Only a person runs the command on the cluster after the merge; no test of the gate holds a client of the cluster or a browser pod under RuntimeClass `gvisor`.
- Group 2: The command also checks that a pod with no client label gets no connection on TCP 3000.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
