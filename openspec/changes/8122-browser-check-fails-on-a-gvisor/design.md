# Design

## Decisions

- **Run the checks in a `batch/v1` Job of CronJob `devops-cli` in namespace `devops`, in place of the port-forward.**: `src/devops_cli/commands/k8s/cluster_jobs.py:def execute_job` already builds such a Job from the CronJob template and follows it, so the command adds no Job plumbing.
- **Run the check Job in namespace `devops`, and not in the browser Service namespace `research` that the refine block of the issue names.**: The pod settings and the image of the check come from the CronJob template of namespace `devops`, which `src/devops_cli/k8s/cluster_job.py:def build_job` copies into the Job.
- **Give the Job and its pod the label `browser-client: "true"` through a new `labels` parameter of `execute_job` and `dry_run_job`.**: `src/devops_cli/k8s/cluster_job.py:def build_job` takes the labels it is given and merges them into the Job and its pod, so no new Job builder is needed.
- **Take the image and the pod settings of the check from the CronJob template, and not from the pod template of the browser workload.**: The browser pod runs the Playwright server, and the checks need the Python client that `pyproject.toml:94:"playwright==1.65.1",` pins and the CronJob image installs.
- **Keep the label `browser-client: "true"` as the control of the browser ingress policy, and select the check Job pods in the egress policy by the Job label.**: `k8s/devops/roadmap-service/deployment.yaml:38:browser-client: "true"` carries the label that the ingress admits, and the probe pod carries the Job label only, so a lost ingress control fails the check.
- **Run the negative probe from a throwaway pod that `probe_from_pod` starts with the Job label and no `browser-client` label.**: `src/devops_cli/k8s/service_probe.py:def probe_from_pod` gives the pod the labels of the caller and deletes it, which repeats the recorded proof that a pod with no label gets `ECONNREFUSED` on TCP 3000.
- **Keep `--dry-run`, which lists the Job calls and the probe pod calls and sends nothing.**: The base requirement `Dry run` keeps its contract, and no request leaves the workstation.
- **Remove `--local-port` and add `--in-cluster`.**: No port-forward remains, so a local port has no meaning, and the Job pod needs one mode in which it runs the checks against the browser Service.
- **Remove `--local-port` from `devops k8s browser-check` alone; the option and its cases stay in `src/devops_cli/commands/k8s/searxng_check.py`, in `src/devops_cli/commands/k8s/mcp_server_check.py` and in `tests/commands/k8s/test_k8s_searxng_check.py`.**: Only the browser check loses its port-forward, so the other check commands keep their own option and no second option changes.
- **Read the page results from the Job logs and map a failed check to exit code 1.**: The browser check can fail while the container exits 0, because the client reports the failure in its output.

## Rejected alternatives

- **Keep `kubectl port-forward` and repair it on the gVisor pod.**: `src/devops_cli/k8s/browser_check.py:def plan_check` starts the plan with the port-forward, and the browser pod under RuntimeClass `gvisor` refuses each connection (issue #8122).
- **Use `kubectl exec` into a long-lived client pod.**: The refine block of issue #8122 rejects it: it needs a client pod outside the check and has no lifecycle for one run.
- **Run the whole check from a one-off pod that `kubectl run` makes.**: It has no Job controller lifecycle; `src/devops_cli/k8s/service_probe.py:def probe_from_pod` shows the manual delete and the name suffix that such a pod needs.
- **Use the image in the pod template of the browser workload for the check Job.**: That pod runs the Playwright server, and the checks need the Python client that `pyproject.toml:94:"playwright==1.65.1",` pins; the browser workload holds no such client.
- **Key the egress policy on the label `browser-client: "true"`.**: The probe pod would then be blocked by the egress policy, so the negative check could not detect the loss of the ingress control that `docs/CLUSTER.md:230:- **Access.** The server has no login, so NetworkPolicy alone controls who connects. The policies of the base and of the homelab overlay admit a pod with the label `browser-client: "true"`. The pods of `roadmap-service` carry the label, and `roadmap-service-to-browser` in `k8s/devops/networkpolicy-research.yaml` gives them the egress. A Job pod cannot connect.` states for the browser server.
- **Check the NetworkPolicy text instead of the live connection.**: The refine block of issue #8122 rejects it: the text proves the policy, not the connection, and the recorded proof shows `ECONNREFUSED` on TCP 3000 from a pod with no label.
- **Skip `--dry-run`.**: The base requirement `Dry run` holds the option, and the issue keeps it.
- **Name the check row `k8s` in the verify and in the scenario, as the earlier plan did.**: `src/devops_cli/config/constants.py:6070:"kube-linter",` is the only row for the product base `k8s/devops` in `CONST_CI_CHECK_ROW_NAMES`, and `src/devops_cli/commands/ci.py:1661:if name not in CHECK_ROW_NAMES:` makes the run refuse an unknown row.

## Unchanged references

- `src/devops_cli/commands/k8s/mcp_server_check.py` (option name): It declares its own `--local-port` option for `devops k8s mcp-server-check`, which keeps its port-forward.
- `src/devops_cli/commands/k8s/searxng_check.py` (option name): It declares its own `--local-port` option for `devops k8s searxng-check`, which keeps its port-forward.
- `tests/commands/k8s/test_k8s_searxng_check.py` (test): Its case for the searxng-check local port stays, because that command keeps the option.

## Security

The change adds an egress rule in `k8s/devops/networkpolicy-research.yaml`: a pod in namespace `devops` with the label `app.kubernetes.io/name: devops-cli-job` may open TCP 3000 to the namespace of the browser Service. That crosses a trust boundary, because the browser server has no login and loads any URL that a caller names. The control that stays is the ingress policy of the browser server: it admits a pod with the label `browser-client: true` only, and only the check Job carries that label. A person must confirm that the ingress policy of the environment tree still keys on that label and not on a namespace. The label probe fails the command when a pod without the label opens the connection, so the cases of `tests/commands/k8s/test_k8s_browser_check.py` fail if that rule breaks.
