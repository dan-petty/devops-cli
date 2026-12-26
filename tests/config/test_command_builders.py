"""Unit tests for centralized command builders."""

from __future__ import annotations

from pathlib import Path

from devops_cli.config.commands import (
    BIN_GIT,
    BIN_GITLEAKS,
    BIN_KUBECTL,
    BIN_KUBELINTER,
    BIN_KUSTOMIZE,
    BIN_KYVERNO,
    BIN_OPA,
    BIN_PLUTO,
    BIN_POLARIS,
    BIN_SEMGREP,
    BIN_TRIVY,
    BIN_UV,
    build_git_diff_cmd,
    build_gitleaks_cmd,
    build_kubectl_cmd,
    build_kubelinter_cmd,
    build_kustomize_build_cmd,
    build_kyverno_validate_cmd,
    build_opa_eval_cmd,
    build_pluto_cmd,
    build_polaris_cmd,
    build_semgrep_cmd,
    build_trivy_scan_cmd,
    build_uv_audit_cmd,
)


def test_command_builders() -> None:
    """Verify that all subprocess command builders return expected argument lists."""
    assert build_git_diff_cmd("feat", "main") == [BIN_GIT, "diff", "main...feat"]

    k8s_cmd = build_kubectl_cmd(["get", "pods"], context="prod-cluster")
    assert k8s_cmd == [BIN_KUBECTL, "--context", "prod-cluster", "get", "pods"]

    assert build_kustomize_build_cmd("overlays/prod") == [BIN_KUSTOMIZE, "build", "overlays/prod"]
    assert build_trivy_scan_cmd("src", "fs") == [
        BIN_TRIVY,
        "fs",
        "src",
        "--severity",
        "HIGH,CRITICAL",
        "--format",
        "json",
        "--quiet",
    ]
    audit = [BIN_POLARIS, "audit", "--format", "json", "--only-show-failed-tests"]
    audit += ["--log-level", "error"]
    assert build_polaris_cmd(config=Path("/srv/infra/.polaris.yaml")) == [
        *audit,
        *("--config", "/srv/infra/.polaris.yaml", "--merge-config"),
    ]
    assert (
        build_polaris_cmd(),
        build_polaris_cmd("k3s"),
        build_polaris_cmd("k3s", namespace="argocd"),
    ) == (
        [*audit],
        [*audit, "--context", "k3s"],
        [*audit, "--namespace", "argocd", "--context", "k3s"],
    )
    assert (
        build_kubelinter_cmd("k8s"),
        build_kubelinter_cmd("renders", config=Path("/srv/tree/.kube-linter.yaml")),
        build_pluto_cmd("k8s"),
        build_pluto_cmd("k8s/deployment.yaml"),
        build_pluto_cmd(Path("/srv/tree/k8s/deployment.yaml"), cwd=Path("/srv/tree/k8s")),
        build_pluto_cmd(Path("/srv/tree/k8s"), cwd=Path("/srv/scratch")),
        build_uv_audit_cmd(),
    ) == (
        [BIN_KUBELINTER, "lint", "k8s", "--format", "json"],
        [
            BIN_KUBELINTER,
            "lint",
            "renders",
            "--format",
            "json",
            "--config",
            "/srv/tree/.kube-linter.yaml",
        ],
        [BIN_PLUTO, "detect-files", "-d", "k8s", "-o", "json"],
        [BIN_PLUTO, "detect", "k8s/deployment.yaml", "-o", "json"],
        [BIN_PLUTO, "detect", "deployment.yaml", "-o", "json"],
        [BIN_PLUTO, "detect-files", "-d", "../tree/k8s", "-o", "json"],
        [BIN_UV, "audit", "--frozen", "--quiet", "--output-format", "json"],
    )
    report = ["--report-format", "json", "--report-path", "-", "--redact"]
    assert (build_gitleaks_cmd("src", no_git=True), build_gitleaks_cmd("src", no_git=False)) == (
        [BIN_GITLEAKS, "dir", *report, "src"],
        [BIN_GITLEAKS, "git", *report, "src"],
    )
    assert build_semgrep_cmd(
        ["src", "docs"],
        configs=["p/default", "rules"],
        exclude_paths=["tests/*"],
    ) == [
        BIN_SEMGREP,
        "scan",
        "--json",
        "--metrics",
        "off",
        "--disable-version-check",
        "--jobs",
        "4",
        "--config",
        "p/default",
        "--config",
        "rules",
        "--disable-nosem",
        "--exclude",
        "tests/*",
        "--quiet",
        "src",
        "docs",
    ]


def test_the_kube_linter_command_builder_passes_each_ignore_pattern() -> None:
    """The builder gives kube-linter one `--ignore-paths` for each pattern of its caller, and no
    option when the caller gives none (#9856)."""
    lint = [BIN_KUBELINTER, "lint", "k8s", "--format", "json"]
    assert (
        build_kubelinter_cmd("k8s", ignore_paths=["/srv/tree/k8s/.data/**"]),
        build_kubelinter_cmd("k8s", ignore_paths=["/a/**", "/b/**"]),
        build_kubelinter_cmd("k8s"),
    ) == (
        [*lint, "--ignore-paths", "/srv/tree/k8s/.data/**"],
        [*lint, "--ignore-paths", "/a/**", "--ignore-paths", "/b/**"],
        lint,
    )


def test_build_trivy_scan_cmd_config_skips_third_party_and_fixture_dirs() -> None:
    """A `config` scan skips `.venv`, `**/.venv`, `**/node_modules`, and `tests/fixtures` once (#5790)."""
    cmd = build_trivy_scan_cmd(Path("."), "config")

    skip_dirs = [cmd[idx + 1] for idx, token in enumerate(cmd) if token == "--skip-dirs"]
    assert skip_dirs == [".venv", "**/.venv", "**/node_modules", "tests/fixtures"]


def test_the_kyverno_command_builder_asks_for_a_policy_report() -> None:
    """Kyverno CLI writes the JSON policy report only with `--policy-report` and
    `--output-format json`. `--output` names a file or folder for the generated resources
    (#11303). `-v 0` makes Kyverno write its parser text to stderr (#11462)."""
    cmd = build_kyverno_validate_cmd("k8s/app.yaml", "policies/policy.yaml")

    assert cmd == [
        BIN_KYVERNO,
        "apply",
        "-v",
        "0",
        "policies/policy.yaml",
        "--resource",
        "k8s/app.yaml",
        "--policy-report",
        "--output-format",
        "json",
    ]
    assert "--output" not in cmd


def test_the_opa_command_builder_queries_the_deny_rule_by_default() -> None:
    """With no query, `opa eval` queries the `deny` rule alone, so `allow` cannot fail the check
    (#11303)."""
    assert build_opa_eval_cmd("policy.rego") == [
        BIN_OPA,
        "eval",
        "--data",
        "policy.rego",
        "--format",
        "json",
        "data.deny",
    ]
