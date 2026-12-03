# Proposal

## Why

The browser-check command cannot check the browser server on the cluster (#8122). The browser pod runs under RuntimeClass `gvisor`, and each port-forward connection answers `connection refused`, so only the port-forward path fails. A person cannot repeat the recorded proofs with the command.

## What Changes

- `src/devops_cli/k8s/browser_check.py` gains `in_cluster_server`, `label_probe_target`, `label_probe_labels`, `plan_label_probe` and the browser client label constants, and drops `plan_check`, `HEALTH_PATH` and the `forward_argv` import, which then has no user.
- `src/devops_cli/commands/k8s/browser_check.py` runs the checks in a Job of CronJob `devops-cli` with the label `browser-client: "true"`, follows it, runs the label probe from a pod with no `browser-client` label, keeps `--dry-run` and exit code 1, drops `--local-port`, and adds `--in-cluster`.
- `src/devops_cli/lang/en/help.py` replaces the help text of `--local-port` with the help text of `--in-cluster`.
- `src/devops_cli/commands/k8s/cluster_jobs.py` lets `execute_job` and `dry_run_job` take extra labels for the Job and its pod.
- `src/devops_cli/config/defaults.py` drops `DEFAULT_BROWSER_CHECK_LOCAL_PORT`.
- `src/devops_cli/k8s/service_probe.py` changes its module docstring: `browser-check` uses `probe_from_pod` and no port-forward, and `searxng-check` keeps its port-forward.
- `k8s/devops/networkpolicy-research.yaml` admits TCP 3000 of the browser Service from the Job pods of the devops-cli.
- `tests/commands/k8s/test_k8s_browser_check.py` covers the command, and `docs/CLUSTER.md`, `k8s/README.md`, `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md` state the in-cluster check and the label probe.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-browser-check`: In-cluster Job replaces the port-forward, The check Job uses the CronJob template, A pod with no browser client label is refused, A failed check exits 1, The check pod reads the browser Service, The `--local-port` option is gone, A public page loads, Dry run
- `k8s-network-policies`: Egress to the browser on TCP 3000

## Impact

- Code: `src/devops_cli/commands/k8s/cluster_jobs.py`, `src/devops_cli/k8s/browser_check.py`, `src/devops_cli/k8s/service_probe.py`, `src/devops_cli/commands/k8s/browser_check.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/config/defaults.py`, `k8s/devops/networkpolicy-research.yaml`
- Documents: `docs/CLUSTER.md`, `docs/CLI_REFERENCE.md`, `docs/commands/k8s.md`, `k8s/README.md`
- Tests: `tests/commands/k8s/test_k8s_run_job.py`, `tests/k8s/test_browser_check.py`, `tests/commands/k8s/test_k8s_browser_check.py`

## Feasibility

- `probes` states, word for word: The path `src/devops_cli/k8s/browser_check.py` is a file of the staging commit. That module holds `SERVICE_PORT = 3000`.
- `probes` states, word for word: The path `tests/k8s/test_browser_check.py` is a file of the staging commit.
- `probes` states, word for word: The path `docs/CLI_REFERENCE.md` is a file of the staging commit.
- `probes` states, word for word: The path `SECURITY.md` is a file of the staging commit.
- `probes` states, word for word: The path `tests/support/tcp_probe.py` is a file of the staging commit.
- `probes` states, word for word: The path `tests/commands/test_k8s_dry_run.py` is a file of the staging commit.
- `read_file` on `src/devops_cli/k8s/browser_check.py` showed `src/devops_cli/k8s/browser_check.py:38:SERVICE_PORT = 3000`, and `src/devops_cli/k8s/browser_check.py:36-38` holds `NAMESPACE = "research"`, `SERVICE = "browser"` and `SERVICE_PORT = 3000`, and `src/devops_cli/k8s/browser_check.py:def internal_targets` names the three internal targets (metadata, Kubernetes API, roadmap Service).
- `src/devops_cli/commands/k8s/browser_check.py:def k8s_browser_check` holds the options `--local-port`, `--context` and `--dry-run`, and `src/devops_cli/k8s/service_probe.py:def forward_service` is the only reach of the server.
- `src/devops_cli/k8s/browser_check.py:def plan_check` starts its plan with the port-forward, and no other line of that module uses the imported `forward_argv`.
- `search_code` for `DEFAULT_BROWSER_CHECK_LOCAL_PORT` returned 3 hits: `src/devops_cli/commands/k8s/browser_check.py:10:from devops_cli.config.defaults import DEFAULT_BROWSER_CHECK_LOCAL_PORT`, `src/devops_cli/commands/k8s/browser_check.py:51:] = DEFAULT_BROWSER_CHECK_LOCAL_PORT,` and `src/devops_cli/config/defaults.py:699:DEFAULT_BROWSER_CHECK_LOCAL_PORT: int = 13001`.
- `read_file` on `src/devops_cli/lang/en/help.py` showed line 516 holds the help text of `browser_check_local_port`: `src/devops_cli/lang/en/help.py:516:Local port of the kubectl port-forward to Service browser. Use a port that no program holds.`, and group 3 replaces that entry.
- `src/devops_cli/commands/k8s/cluster_jobs.py:def execute_job` builds the Job from the CronJob template and follows it to its exit code, and `src/devops_cli/commands/k8s/cluster_jobs.py:def dry_run_job` lists the same calls.
- `src/devops_cli/k8s/cluster_job.py:def build_job` merges the labels of its caller into the Job and its pod, and `src/devops_cli/k8s/cluster_job.py:def _labelled` keeps the cluster-job label.
- `src/devops_cli/k8s/service_probe.py:def probe_from_pod` starts a pod with the labels of its caller, tries a TCP connect and deletes the pod.
- `k8s/devops/networkpolicy-research.yaml:52:# The roadmap Service calls the browser server in namespace research on TCP 3000 (#8050). No policy` shows that the staged tree gives no Job pod TCP 3000, so group 5 adds that egress rule and replaces that comment.
- `read_file` on `k8s/devops/networkpolicy-research.yaml` showed the policy `searxng-stage-clients` selects the pod label `app.kubernetes.io/name: devops-cli-job`, which the new policy selects too.
- `read_file` on `src/devops_cli/commands/ci.py` showed the row `kube-linter` at `src/devops_cli/commands/ci.py:1063:name="kube-linter",`, whose command is `src/devops_cli/commands/ci.py:1065:cmd=["uv", "run", "devops", "k8s", "lint", "k8s/devops"],`.
- `read_file` on `src/devops_cli/config/constants.py` showed `src/devops_cli/config/constants.py:6070:"kube-linter",` inside `CONST_CI_CHECK_ROW_NAMES`, and the tuple holds no row named `k8s`.
- `src/devops_cli/commands/ci.py:1661:if name not in CHECK_ROW_NAMES:` in `src/devops_cli/commands/ci.py:def _row_name_callback` refuses an unknown row, so group 5 and the `k8s-network-policies` scenario name the row `kube-linter` and not `k8s`.
- `search_code` for `name="k8s"` in `src/devops_cli/commands/ci.py` returned no match, so no check row named `k8s` exists at the staging commit.
- `references` for `--local-port` listed 8 files, and the three outside this change keep their own option: `src/devops_cli/commands/k8s/mcp_server_check.py`, `src/devops_cli/commands/k8s/searxng_check.py` and `tests/commands/k8s/test_k8s_searxng_check.py`. The decision below keeps each of them unchanged.
- `references` for `browser_check_local_port` listed 2 files, `src/devops_cli/commands/k8s/browser_check.py` and `src/devops_cli/lang/en/help.py`, and group 3 changes both.
- `references` for `plan_check` and for `HEALTH_PATH` listed the module `src/devops_cli/k8s/browser_check.py` and the two modules that groups 3 and 4 change, `src/devops_cli/commands/k8s/browser_check.py` and `tests/k8s/test_browser_check.py`; each other file of those answers holds its own symbol of that name.
- `read_spec` for `k8s-browser-check` showed the requirements `Dry run` and `A public page loads`, which the delta modifies, and no requirement that names `--local-port`.
- `read_spec` for `k8s-network-policies` showed the purpose `The isolation invariants of the NetworkPolicies of the product base k8s/devops`, and no requirement with the added name.
- `list_files` on `tests/commands/k8s` holds no test module for the browser-check command, so group 3 creates one.
- The premise of issue #8122 is the port-forward failure on the gVisor browser pod. This run holds no client of the cluster, so that live fact is `not checked` here, and the body of the issue is its evidence.
- The ingress policy of the browser server lives in the environment tree of an infra repo, which this run cannot read, so that it admits the label from namespace `devops` is `not checked`.
- `src/devops_cli/commands/k8s/cluster_jobs.py:def execute_job` needs a client of the cluster (`kubectl`) and a network to the API server.
- `src/devops_cli/k8s/service_probe.py:def probe_from_pod` needs a client of the cluster (`kubectl`) and a network to the API server.
- `src/devops_cli/k8s/browser_check.py:def run_checks` needs a client of a browser server and a network to that server; it runs in the check Job pod, which calls the browser Service.
- `src/devops_cli/commands/k8s/cluster_jobs.py:def dry_run_job` needs no checkout, no client and no network.
- The plan introduces no new command and no new verify program, so no new failure class applies. The verifies run `uv run devops ci test`, `uv run devops ci docs`, `uv run devops ci --check --only kube-linter` and `! git grep`, whose programs `uv`, `devops`, `pytest`, `kubectl` and `kube-linter` come from the runner image.
- The check Job pod keeps the pod settings of the CronJob template: `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `capabilities.drop: ALL`, `allowPrivilegeEscalation: false` and `seccompProfile: RuntimeDefault`.
- The first checks of the implementation are `uv run devops ci test tests/commands/k8s/test_k8s_run_job.py`, `uv run devops ci test tests/k8s/test_browser_check.py` and `uv run devops ci test tests/commands/k8s/test_k8s_browser_check.py`.
- A person merges the plan and then runs the browser check on the cluster; that live run is the only proof of the criterion about RuntimeClass `gvisor`.
- The `verify_form` finding of this round is corrected: group 5 and the `k8s-network-policies` scenario name the row `kube-linter`, which `CONST_CI_CHECK_ROW_NAMES` holds, and not the row `k8s`, which the tuple does not hold.

## Existing Tool Considered

kubectl (https://github.com/kubernetes/kubectl), Apache-2.0, last activity 2026-11-25, in use: `devops k8s run-job` builds a Job from a CronJob template and follows it, and `devops k8s searxng-check` probes a service from a throwaway pod. The command reuses `execute_job` and `probe_from_pod`, so it builds no connection path and adds no Kubernetes client library.

## Dependencies

None.
