# Design

## Decisions

- Remove `devops/roadmap-service-llm-key` from `CLUSTER_SECRETS` so `devops k8s push-secrets` and `devops k8s deploy-stack` never inspect or push an ESO-owned key.
- Define `_ROADMAP_SERVICE_LLM_KEY_SECRET` locally inside `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py` so `devops k8s bootstrap-roadmap-key` continues to work without changing its contract or docs.
- Update the Cluster Secrets section of `k8s/README.md` to name External Secrets as the owner of `devops/roadmap-service-llm-key` key `api-key`.

## Rejected alternatives

- **Skip keys owned by another field manager in `push-secrets`:** Hides unexpected ownership conflicts and adds unnecessary skip logic.
- **Disable the drift stop for `roadmap-service-llm-key`:** Still fights External Secrets on write.
