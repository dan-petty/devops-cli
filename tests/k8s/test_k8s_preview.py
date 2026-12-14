"""Tests for the credential-free `k8s/preview` Kustomize stack (#8874)."""

from __future__ import annotations

from pathlib import Path

import yaml

from devops_cli.config.settings import Settings

_REPO_ROOT = Path(__file__).resolve().parents[2]
_PREVIEW_DIR = _REPO_ROOT / "k8s" / "preview"
_CLUSTER_SCOPED_KINDS = frozenset(
    {
        "Namespace",
        "ClusterRole",
        "ClusterRoleBinding",
        "CustomResourceDefinition",
        "PersistentVolume",
        "StorageClass",
        "IngressClass",
        "PriorityClass",
        "APIService",
        "MutatingWebhookConfiguration",
        "ValidatingWebhookConfiguration",
    }
)


def test_preview_configmap_loads_into_settings_with_preview_enabled() -> None:
    """`k8s/preview/configmap.yaml` parses cleanly as `Settings` with `service.preview=True`."""
    manifest = yaml.safe_load((_PREVIEW_DIR / "configmap.yaml").read_text(encoding="utf-8"))
    assert manifest["kind"] == "ConfigMap"
    raw_cfg = yaml.safe_load(manifest["data"]["devops-cli.yaml"])
    settings = Settings.model_validate(raw_cfg)
    assert settings.service.preview is True
    assert settings.service.repos == []
    assert settings.telemetry.enabled is False


def test_preview_manifests_have_no_cluster_scoped_objects_or_secrets() -> None:
    """Every manifest listed in `k8s/preview/kustomization.yaml` is namespaced and Secret-free."""
    kustomization = yaml.safe_load(
        (_PREVIEW_DIR / "kustomization.yaml").read_text(encoding="utf-8")
    )
    assert "namespace" not in kustomization
    resources = kustomization["resources"]
    assert resources

    for rel in resources:
        text = (_PREVIEW_DIR / rel).read_text(encoding="utf-8")
        assert "secretKeyRef" not in text
        assert "secretName" not in text
        assert "secretRef" not in text
        for doc in yaml.safe_load_all(text):
            if doc is None:
                continue
            kind = doc.get("kind")
            assert kind != "Secret"
            assert kind not in _CLUSTER_SCOPED_KINDS
            assert "namespace" not in doc.get("metadata", {})
