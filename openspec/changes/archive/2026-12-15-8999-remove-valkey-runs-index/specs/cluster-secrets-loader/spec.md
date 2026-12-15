## MODIFIED Requirements

### Requirement: Environment rows removed from code
The module `src/devops_cli/k8s/cluster_secrets.py` MUST contain no environment Secret rows after the change.

#### Scenario: No moved stack rows remain
- **WHEN** the test `tests/k8s/test_cluster_secret_source.py` runs `git grep -n -E 'stack=(BASE_STACK|"(chat|gitea|infra)")' src/`
- **THEN** the command finds no match, and `git grep -n 'name="valkey-' src/devops_cli/k8s/cluster_secrets.py` finds only `valkey-devops-auth` and `valkey-roadmap-auth`.
