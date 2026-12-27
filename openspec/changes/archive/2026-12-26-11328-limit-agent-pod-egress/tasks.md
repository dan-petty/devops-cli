# Tasks

## 1. Proxy and policies

- [x] 1.1 Add the three kube-linter checks. On the manifests of `main`, `agent-pod-public-egress` names `devops-default-perimeter-egress` and `argo-workflow-egress`.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
- [x] 1.2 Add the proxy `agent-egress` with its allow-list, Service, disruption budget and policies.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 1.3 Take the agent pods out of the perimeter policy, and give both templates the label and the proxy variables.
  - Verification: `$ uv run pre-commit run argo-lint --hook-stage manual --all-files`

## 2. Clients

- [x] 2.1 Add the setting `egress.proxy_url` and send the public HTTP clients through it.
  - Verification: `$ uv run pytest -n 0 --no-cov -q tests/http/test_http_egress.py`
- [x] 2.2 Pass `HTTPS_PROXY` and `NO_PROXY` to child processes and to the agent shell, with no credential.
  - Verification: `$ uv run pytest -n 0 --no-cov -q tests/core/test_subprocess_env_boundary.py tests/roadmap/phases/test_roadmap_phase_agent.py`
- [x] 2.3 Name the reachable hosts in the stage prompt.
  - Verification: `$ ! git grep -n -F "public HTTPS hosts" -- src openspec/specs`

## 3. After the release

- Pending an agent: read that no policy admits the pods to a public address, with `kubectl get networkpolicy -n devops -o yaml`.
- Pending an agent: from an `agent` container, `curl https://example.com` fails and `curl https://github.com` passes.
- Pending an agent: read that one stage unit and one implement unit ended Succeeded and that `uv.lock` did not change, with `kubectl get workflows -n devops`.
- Pending an agent: read the refused hosts of the first week in Loki with `{namespace="devops", container="agent-egress"} |= "route not found"`.
- Pending a person: review the diff in tuicr
