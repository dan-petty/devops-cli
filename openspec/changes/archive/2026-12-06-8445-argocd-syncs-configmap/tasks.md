# Tasks

## 1. Documents

- [x] 1.1 Update `k8s/README.md` `Accepted exceptions` and live-value/revert rules
  - Verification: `$ git grep -n -E 'patch configmap devops-cli-config|only command that creates its ConfigMap|ConfigMap is not under Argo CD|does not hold the Secrets.*ConfigMap' -- docs k8s/README.md`
- [x] 1.2 Update `docs/CLUSTER.md` Argo CD sync description and remove stale `kubectl patch` text
  - Verification: `$ git grep -n -E 'patch configmap devops-cli-config|only command that creates its ConfigMap|ConfigMap is not under Argo CD|does not hold the Secrets.*ConfigMap' -- docs k8s/README.md`

## 2. Specifications & Checks

- [x] 2.1 Update the 7 OpenSpec capabilities with `MODIFIED` deltas replacing `k8s/devops/configmap.example.yaml` with `k8s/devops/configmap.yaml`
  - Verification: `$ git grep -n configmap.example.yaml -- openspec/specs ':!openspec/specs/roadmap-stage'`
- [x] 2.2 Archive change and run `rumdl-check`, `docs-check`, `openspec validate --all --strict`, and `make lint`
  - Verification: `$ uv run pre-commit run rumdl-check --all-files && uv run devops docs check && uv run devops openspec validate --all --strict && make lint`
