## REMOVED Requirements

### Requirement: The SearXNG metrics Secret row comes from the keyring
**Reason**: `dan-petty/homelab#898` moved `searxng-metrics-auth` into `research/searxng-metrics-auth` with a 32-byte hex password generator, and `tests/invariants/test_k8s_searxng.py` was deleted.
**Migration**: Behavior is covered by `tests/k8s/test_cluster_secrets_file.py` and `tests/k8s/test_cluster_secret_push.py`, and specified by `The SearXNG metrics Secret row generates a missing password`.

## ADDED Requirements

### Requirement: The SearXNG metrics Secret row generates a missing password
The cluster Secret push table SHALL name row `research/searxng-metrics-auth` of type `kubernetes.io/basic-auth` with literal user `searxng`, keyring password `searxng_metrics_password`, and deployment restart `deployment/searxng`, and `OPTIONAL_FEATURE_SECRETS` SHALL name the row. A push SHALL generate a missing password as 32 hex bytes.

#### Scenario: The metrics Secret row generates a missing password
- **WHEN** the cluster Secret table defines generator entries and `tests/k8s/test_cluster_secrets_file.py` plus `tests/k8s/test_cluster_secret_push.py` run
- **THEN** generator rows load cleanly and generated passwords are stored in the keyring before applying the Secret
