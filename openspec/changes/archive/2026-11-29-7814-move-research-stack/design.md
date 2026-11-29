# Design

## Decisions
- Add `"research"` before `"devops"` in `CONST_K8S_STACKS` and `APPLICATIONS_BY_STACK` so `--stack all` deploys/syncs `research` before `devops`.
- Keep `k8s/devops/networkpolicy-research.yaml` strictly single-type (`Egress`) selecting `roadmap-service` (`searxng-clients`, `roadmap-service-to-crawl4ai`) and `roadmap-stage` Jobs (`searxng-stage-clients`) targeting `kubernetes.io/metadata.name: research`, complying with kube-router single-direction policy constraints and `tests/gate/k8s_checks/network_policies.py`.
- Retain `roadmap-service` and `stage` Job environment/admission controls targeting `http://searxng.research.svc.cluster.local:8080` and `http://crawl4ai.research.svc.cluster.local:11235` while delegating `research/*` Kubernetes secrets exclusively to `dan-petty/homelab/k8s/cluster-secrets.toml` (only `adopt_from = "research/crawl4ai"` remains on `devops/devops-cli`).

## Rejected alternatives
- Keeping `searxng` and `crawl4ai` manifests inside `k8s/devops/` alongside `k8s/research/`: rejected because Argo CD or duplicate cluster resources would conflict with `dan-petty/homelab` owning namespace `research`.
- Combining ingress and egress rules into one `NetworkPolicy`: rejected because `kube-router` and `tests/gate/k8s_checks/network_policies.py` forbid mixed-type policies.
