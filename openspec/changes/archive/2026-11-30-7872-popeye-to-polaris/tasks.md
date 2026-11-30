# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the Polaris adapter, the audit command, the agent tool and the sandbox profile, over a recorded Polaris run
  - Verification: `$ uv run devops ci test tests/security/test_secops.py`
- [x] 1.2 Replace the Popeye adapter, command builder and names with Polaris
  - Verification: `$ uv run devops ci test tests/commands/test_k8s_audit.py`
  - Verification: `$ uv run devops ci test tests/security/test_kube_api_network_profile.py`

## 2. Documents

- [x] 2.1 Update the documents, the knowledge base manual and the generated references
  - Verification: `$ uv run devops docs check`
