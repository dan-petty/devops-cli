"""The workloads of the devops stack on the digest that Image Updater sets, and the ConfigMap that
no commit holds (#2164)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import yaml

from devops_cli.config.constants import (
    CONST_RUNNER_PHASE_AGENT,
    CONST_RUNNER_PHASE_PREPARE,
    CONST_RUNNER_PHASE_PUBLISH,
)
from tests.gate.k8s_render import applied_documents, pod_containers
from tests.support.paths import REPO_ROOT

DEVOPS_DIR = REPO_ROOT / "k8s" / "devops"


def check_each_workload_runs_the_digest_image_updater_sets_and_pulls_it_only_when_missing(
    tmp_path: Path,
) -> None:
    """Application devops renders each CronJob, Deployment and WorkflowTemplate of the devops-cli
    images on Image Updater's digest (#1485, #4566).

    Git names the image untagged, and Argo CD adds the Application's `spec.source.kustomize.images`
    entry, which sets the digest, to the kustomization it builds, as the kustomization that this
    check writes does. The image field of a WorkflowTemplate is not a field that kustomize knows,
    so the `configurations` entry of `k8s/devops/kustomization.yaml` names it. A tag of `latest`
    would default the pull policy to Always, so each container sets IfNotPresent.
    """
    service = "ghcr.io/dan-petty/devops-cli/service"
    runner = "ghcr.io/dan-petty/devops-cli/runner"
    digest = f"sha256:{'0' * 64}"
    (tmp_path / "kustomization.yaml").write_text(
        yaml.safe_dump(
            {
                "resources": [os.path.relpath(DEVOPS_DIR, tmp_path)],
                # Image Updater writes the entry of the runner in the Application (#2667).
                "images": [
                    {"name": service, "newTag": "latest", "digest": digest},
                    {"name": runner, "newTag": "latest", "digest": digest},
                ],
            }
        ),
        encoding="utf-8",
    )
    rendered = subprocess.run(
        ["kubectl", "kustomize", str(tmp_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout
    containers = {
        (workload["kind"], name, container["image"], container["imagePullPolicy"])
        for workload in yaml.safe_load_all(rendered)
        if workload
        for name, container in pod_containers(workload)
    }
    # Suspended CronJob template `service-probe` pins a third-party image by tag and digest
    # (#6411), and Renovate updates the pin.
    probe = next(c for c in containers if c[1] == "probe")
    assert probe[0] == "CronJob"
    assert probe[2].startswith("busybox:")
    assert "@sha256:" in probe[2]
    containers.discard(probe)
    # Deployment `valkey-roadmap` runs the two images of the shared Valkey base of dan-petty/infra,
    # which pins each by tag and digest (#7294). A new release tag of the base updates the pins.
    valkey = {c for c in containers if c[1] in ("valkey", "exporter")}
    containers -= valkey
    assert (
        {c[0] for c in valkey},
        sorted(c[1] for c in valkey),
        [c[1] for c in valkey if "@sha256:" not in c[2]],
    ) == ({"Deployment"}, ["exporter", "valkey"], [])
    # Each container of the runner image gets the digest, the init containers of the runner
    # template (#3700) and the template of WorkflowTemplate infra-drift too.
    runners = {c for c in containers if c[2].startswith(runner)}
    containers -= runners
    assert (
        {c[2:] for c in runners},
        {CONST_RUNNER_PHASE_PREPARE, CONST_RUNNER_PHASE_AGENT, CONST_RUNNER_PHASE_PUBLISH}
        <= {c[1] for c in runners},
    ) == ({(f"{runner}:latest@{digest}", "IfNotPresent")}, True)
    assert containers == {
        ("CronJob", "devops-cli", f"{service}:latest@{digest}", "IfNotPresent"),
        ("Deployment", "mcp-server", "ghcr.io/dan-petty/devops-cli/mcp-server", "IfNotPresent"),
        ("Deployment", "service", f"{service}:latest@{digest}", "IfNotPresent"),
        ("WorkflowTemplate", "ingest", f"{service}:latest@{digest}", "IfNotPresent"),
        ("WorkflowTemplate", "version", f"{service}:latest@{digest}", "IfNotPresent"),
    }


def check_application_devops_checks_in_parameterized_configmaps() -> None:
    """Checked-in ConfigMaps (`devops-cli-config`, `devops-cli-config-sandbox`, and
    `devops-cli-config-overrides`) render cleanly from git with credential-free sandbox config."""
    from devops_cli.config.yaml_errors import parse_config_yaml
    from devops_cli.security.sanitizer import drop_credential_keys

    docs = applied_documents(DEVOPS_DIR)
    configmaps = {
        d["metadata"]["name"]: d
        for d in docs
        if d["kind"] == "ConfigMap"
        and "metadata" in d
        and d["metadata"]["name"].startswith("devops-cli-config")
    }
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "k8s/devops/configmap.yaml"],
        cwd=REPO_ROOT,
        check=False,
        timeout=30,
    ).returncode
    tracked = subprocess.run(
        [
            "git",
            "ls-files",
            "k8s/devops/configmap.yaml",
            "k8s/devops/configmap-sandbox.yaml",
            "k8s/devops/configmap-overrides.yaml",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.splitlines()

    base_cfg = parse_config_yaml(configmaps["devops-cli-config"]["data"]["devops-cli.yaml"])
    sandbox_cfg = parse_config_yaml(
        configmaps["devops-cli-config-sandbox"]["data"]["devops-cli.yaml"]
    )
    overrides_cfg = parse_config_yaml(
        configmaps["devops-cli-config-overrides"]["data"]["overrides.yaml"]
    )
    assert (
        sorted(configmaps),
        ignored != 0,
        sorted(tracked),
        sandbox_cfg == drop_credential_keys(base_cfg),
        overrides_cfg,
    ) == (
        ["devops-cli-config", "devops-cli-config-overrides", "devops-cli-config-sandbox"],
        True,
        [
            "k8s/devops/configmap-overrides.yaml",
            "k8s/devops/configmap-sandbox.yaml",
            "k8s/devops/configmap.yaml",
        ],
        True,
        {},
    )
