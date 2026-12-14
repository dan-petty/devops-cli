# Proposal: #9841

## Why

External Secrets (`externalsecrets.external-secrets.io/roadmap-service-llm-key`) now owns field `api-key` of Secret `devops/roadmap-service-llm-key`. Because `CLUSTER_SECRETS` still declared a push row reading keyring `roadmap_service_llm_key`, every `devops k8s push-secrets` and `devops k8s deploy-stack` run on the `devops` stack failed with `Live values differ from the keyring: devops/roadmap-service-llm-key api-key`.

## What Changes

- Remove the `devops/roadmap-service-llm-key` row from `CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py`.
- Keep `devops k8s bootstrap-roadmap-key` self-contained by holding its local `ClusterSecret` definition in `src/devops_cli/commands/k8s/roadmap_key_bootstrap.py`.
- Update the Cluster Secrets section of `k8s/README.md` to state that External Secrets owns Secret `devops/roadmap-service-llm-key` key `api-key` and remove it from the `push-secrets` table.
- Update existing `CLUSTER_SECRETS` tests and add regression tests in `tests/k8s/test_cluster_secret_push.py`.

## Capabilities

- `cluster-secret-keys`: omit ESO-owned `devops/roadmap-service-llm-key` from the product `CLUSTER_SECRETS` table.

## Impact

- Unblocks `devops k8s push-secrets` and `devops k8s deploy-stack` on the `devops` stack.
- Leaves `devops k8s bootstrap-roadmap-key` and its docs intact.

## Feasibility

- Verified `CLUSTER_SECRETS` holds `devops/roadmap-service-llm-key` in `src/devops_cli/k8s/cluster_secrets.py` and `roadmap_key_bootstrap.py` is the only other caller.

## Existing Tool Considered

External Secrets (`https://github.com/external-secrets/external-secrets`, Apache-2.0, verdict `in-use`) already owns the live Secret key. This change removes the redundant push row and updates `k8s/README.md` (estimated 20,000 tokens and 30 minutes).
