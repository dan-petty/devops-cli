"""The roadmap Service uses its own ESO-owned gateway key, not `push-secrets` (#3685, #9841)."""

from __future__ import annotations

from devops_cli.k8s.cluster_secrets import CLUSTER_SECRETS


def test_the_eso_owned_key_is_not_in_the_cluster_secret_table() -> None:
    assert [
        secret for secret in CLUSTER_SECRETS if secret.ref == "devops/roadmap-service-llm-key"
    ] == []
