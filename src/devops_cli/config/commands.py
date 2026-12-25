"""Centralized subprocess command definitions, binary names, and argument builders."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from devops_cli.config.constants import (
    CONST_K8S_MANIFEST_EXTENSIONS,
    CONST_KUBECONFORM_DEFAULT_SCHEMA_LOCATION,
    CONST_SEMGREP_JOBS,
    CONST_TRIVY_CONFIG_SCAN_TYPE,
    CONST_TRIVY_CONFIG_SKIP_DIRS,
)
from devops_cli.config.defaults import (
    DEFAULT_TRIVY_HIGH_SEVERITY,
    DEFAULT_TRIVY_SCAN_TYPE,
)

# ── Binary Names ─────────────────────────────────────────────────────────────
BIN_ACTIONLINT: str = "actionlint"
BIN_ARGOCD: str = "argocd"
BIN_BANDIT: str = "bandit"
BIN_BASH: str = "bash"
BIN_COSIGN: str = "cosign"
BIN_DAGGER: str = "dagger"
BIN_DEVOPS: str = "devops"
BIN_DIFFT: str = "difft"
BIN_FIND: str = "find"
BIN_GIT: str = "git"
BIN_GITLEAKS: str = "gitleaks"
BIN_GO: str = "go"
BIN_GOLANGCI_LINT: str = "golangci-lint"
BIN_HELM: str = "helm"
BIN_K6: str = "k6"
BIN_KONMON: str = "konmon"
BIN_KUBECTL: str = "kubectl"
BIN_KUBELINTER: str = "kube-linter"
BIN_KUSTOMIZE: str = "kustomize"
BIN_KYVERNO: str = "kyverno"
BIN_MYPY: str = "mypy"
BIN_NODE: str = "node"
BIN_OPA: str = "opa"
BIN_OPENSPEC: str = "openspec"
BIN_OSV_SCANNER: str = "osv-scanner"
BIN_PLUTO: str = "pluto"
BIN_POLARIS: str = "polaris"
BIN_PV_MIGRATE: str = "pv-migrate"
BIN_PRE_COMMIT: str = "pre-commit"
BIN_RUFF: str = "ruff"
BIN_SCORECARD: str = "scorecard"
BIN_SEMGREP: str = "semgrep"
BIN_STERN: str = "stern"
BIN_TRIVY: str = "trivy"
BIN_UV: str = "uv"
BIN_ZIZMOR: str = "zizmor"


# ── Command Argument List Builders ───────────────────────────────────────────


def build_git_diff_cmd(branch: str, base: str) -> list[str]:
    """Build a git diff command between two branches."""
    return [BIN_GIT, "diff", f"{base}...{branch}"]


def build_kubectl_cmd(args: Sequence[str], context: str | None = None) -> list[str]:
    """Build a kubectl command with optional context flag."""
    cmd = [BIN_KUBECTL]
    if context:
        cmd.extend(["--context", context])
    cmd.extend(args)
    return cmd


def build_kubeconform_schema_args(locations: Sequence[str]) -> list[str]:
    """The `-schema-location` arguments of kubeconform: none for no location, else each distinct
    location in the given order, after the default one when the locations do not hold it (#11463)."""
    default = CONST_KUBECONFORM_DEFAULT_SCHEMA_LOCATION
    if not locations:
        return []
    ordered = locations if default in locations else (default, *locations)
    return [part for value in dict.fromkeys(ordered) for part in ("-schema-location", value)]


def build_kustomize_build_cmd(target_path: Path | str) -> list[str]:
    """Build a kustomize build command."""
    return [BIN_KUSTOMIZE, "build", str(target_path)]


def build_trivy_scan_cmd(
    target: Path | str,
    scan_type: str = DEFAULT_TRIVY_SCAN_TYPE,
    severity: str = DEFAULT_TRIVY_HIGH_SEVERITY,
) -> list[str]:
    """Build an Aqua Trivy security scan command."""
    cmd = [
        BIN_TRIVY,
        scan_type,
        str(target),
        "--severity",
        severity,
        "--format",
        "json",
        "--quiet",
    ]
    if scan_type == CONST_TRIVY_CONFIG_SCAN_TYPE:
        for skip_dir in CONST_TRIVY_CONFIG_SKIP_DIRS:
            cmd.extend(("--skip-dirs", skip_dir))
    return cmd


def build_trivy_sbom_cmd(
    target: Path | str,
    format_type: str = "cyclonedx",
) -> list[str]:
    """Build an Aqua Trivy SBOM generation command (#1439)."""
    trivy_format = "spdx-json" if format_type in ("spdx", "spdx-json") else "cyclonedx"
    return [
        BIN_TRIVY,
        "fs",
        "--format",
        trivy_format,
        str(target),
    ]


def build_osv_fetch_cmd(lockfiles: Sequence[Path | str]) -> list[str]:
    """Build the osv-scanner command that downloads the offline database of each ecosystem that
    `lockfiles` use (#2131). It prints a JSON report that names the ecosystem of every package, not
    only of those with a vulnerability: `--all-packages`."""
    cmd = [
        BIN_OSV_SCANNER,
        "scan",
        "source",
        "--format",
        "json",
        "--offline-vulnerabilities",
        "--download-offline-databases",
        "--all-packages",
    ]
    for lockfile in lockfiles:
        cmd.extend(["--lockfile", str(lockfile)])
    return cmd


def build_trivy_db_fetch_cmd() -> list[str]:
    """Build the Trivy command that downloads the vulnerability database and scans nothing (#2131)."""
    return [BIN_TRIVY, DEFAULT_TRIVY_SCAN_TYPE, "--download-db-only", "--quiet"]


def build_trivy_checks_fetch_cmd(empty_dir: Path | str) -> list[str]:
    """Build the Trivy command that downloads the checks bundle: `trivy config` over an empty
    directory fetches the bundle and finds nothing to check (#2131)."""
    return [BIN_TRIVY, "config", str(empty_dir), "--format", "json", "--quiet"]


def build_osv_scan_cmd(
    target_path: Path | str,
    *,
    lockfiles: Sequence[Path | str] | None = None,
    offline: bool = True,
) -> list[str]:
    """Build an OSV-Scanner security scan command (#1146)."""
    cmd = [
        BIN_OSV_SCANNER,
        "scan",
        "source",
        "--format",
        "json",
    ]
    if offline:
        cmd.extend(["--offline", "--offline-vulnerabilities"])
    cmd.extend(["--all-packages", "--all-vulns"])
    targets = lockfiles or [target_path]
    for lf in targets:
        cmd.extend(["--lockfile", str(lf)])
    return cmd


def build_polaris_cmd(
    context: str | None = None, namespace: str | None = None, config: Path | None = None
) -> list[str]:
    """Build a Polaris cluster audit that reports the failed checks as JSON, over `namespace` or,
    with none, over every namespace. With `config`, Polaris merges that file with its default
    checks, so the file holds only what differs. `--log-level error` leaves only errors on standard
    error."""
    cmd = [BIN_POLARIS, "audit", "--format", "json", "--only-show-failed-tests"]
    cmd.extend(["--log-level", "error"])
    if namespace:
        cmd.extend(["--namespace", namespace])
    if context:
        cmd.extend(["--context", context])
    if config is not None:
        cmd.extend(["--config", str(config), "--merge-config"])
    return cmd


def build_kubelinter_cmd(
    target_path: Path | str,
    config: Path | None = None,
    *,
    require_objects: bool = False,
    ignore_paths: Sequence[str] | None = None,
) -> list[str]:
    """Build a kube-linter manifest scanner command. With `config`, kube-linter reads that config
    file in place of a `.kube-linter.yaml` in its working directory. With `require_objects`, it
    fails a target that holds no Kubernetes object. `ignore_paths` holds one `**` pattern of the
    paths that kube-linter skips, which its own matcher reads against the walk (#9856)."""
    cmd = [BIN_KUBELINTER, "lint", str(target_path), "--format", "json"]
    for pattern in ignore_paths or ():
        cmd.extend(["--ignore-paths", pattern])
    if config is not None:
        cmd.extend(["--config", str(config)])
    if require_objects:
        cmd.append("--fail-if-no-objects-found")
    return cmd


def build_pluto_cmd(
    target_path: Path | str,
    binary_name: str = BIN_PLUTO,
    target_versions: str | None = None,
    *,
    cwd: Path | None = None,
) -> list[str]:
    """Build a Pluto deprecated Kubernetes API scanner command.

    Pluto writes each `filePath` as its working directory joined to the path it read
    (`CheckForAPIVersion` in `pkg/finder/finder.go` of FairwindsOps/pluto), so a command that
    starts in `cwd` names the target relative to `cwd` (#1434).
    """
    p = Path(target_path)
    named = os.path.relpath(p, cwd) if cwd is not None else str(target_path)
    if p.is_file() or (not p.is_dir() and p.suffix.lower() in CONST_K8S_MANIFEST_EXTENSIONS):
        cmd = [binary_name, "detect", named, "-o", "json"]
    else:
        cmd = [binary_name, "detect-files", "-d", named, "-o", "json"]
    if target_versions:
        cmd.extend(["--target-versions", target_versions])
    return cmd


def build_uv_audit_cmd() -> list[str]:
    """Build the uv command that audits the `uv.lock` of the project in its working directory and
    writes a JSON report on stdout (#2106).

    `--frozen` audits the lockfile as it is: without it, uv locks the project again first and
    rewrites a stale `uv.lock`. `--quiet` drops the preview warnings that uv writes on stderr
    before an error, which would fill the reason of a failed scan; uv still writes the report
    and each error.
    """
    return [BIN_UV, "audit", "--frozen", "--quiet", "--output-format", "json"]


def build_openspec_cmd(*args: str) -> list[str]:
    """Build an `openspec` command: the pinned OpenSpec's program, then its arguments."""
    return [BIN_OPENSPEC, *args]


def build_gitleaks_cmd(
    target_path: Path | str,
    no_git: bool = True,
    *,
    config_path: Path | str | None = None,
) -> list[str]:
    """Build a Gitleaks scan of the files at `target_path` (`dir`), or with `no_git` false of the
    history of its repository (`git`). Gitleaks writes its JSON report only to `--report-path`, so
    `-` sends it to stdout, and `--redact` keeps each secret out of the report (#1434)."""
    scan = "dir" if no_git else "git"
    report = ["--report-format", "json", "--report-path", "-", "--redact"]
    config = ["--config", str(config_path)] if config_path is not None else []
    return [BIN_GITLEAKS, scan, *report, *config, str(target_path)]


def build_zizmor_cmd(*targets: Path | str) -> list[str]:
    """Build a zizmor GitHub Actions audit with no network access and JSON output. With
    `--no-exit-codes` zizmor exits 0 whatever it finds, so any other exit means it did not run."""
    return [BIN_ZIZMOR, "--offline", "--no-exit-codes", "--format", "json", *map(str, targets)]


def build_semgrep_cmd(
    targets: Sequence[Path | str],
    configs: Sequence[str],
    exclude_paths: Sequence[str] = (),
    exclude_rules: Sequence[str] = (),
) -> list[str]:
    """Build a Semgrep scan: JSON on stdout, no metrics sent, no version check, a fixed number
    of jobs, and every finding reported whatever inline `nosemgrep` marker it carries. Every
    `semgrep scan` devops-cli starts is built here (#1144). The fixed jobs keep the address space
    of a scan the same on each host (`CONST_SEMGREP_JOBS`, #2096). Semgrep skips each rule whose
    id `exclude_rules` names (#1024)."""
    cmd = [
        BIN_SEMGREP,
        "scan",
        "--json",
        "--metrics",
        "off",
        "--disable-version-check",
        "--jobs",
        str(CONST_SEMGREP_JOBS),
    ]
    for config in configs:
        cmd.extend(["--config", config])
    cmd.append("--disable-nosem")
    for exclude_path in exclude_paths:
        cmd.extend(["--exclude", exclude_path])
    for exclude_rule in exclude_rules:
        cmd.extend(["--exclude-rule", exclude_rule])
    cmd.append("--quiet")
    cmd.extend(map(str, targets))
    return cmd


def build_kyverno_validate_cmd(
    manifest_path: Path | str,
    policy_path: Path | str | None = None,
) -> list[str]:
    """Build a Kyverno CLI validate command for Kubernetes admission policies.

    `--policy-report` with `--output-format json` requests the JSON policy report that the parser
    reads. `--output` names a file or a folder for the generated resources (#11303).
    """
    cmd = [BIN_KYVERNO, "apply"]
    if policy_path:
        cmd.append(str(policy_path))
    cmd.extend(["--resource", str(manifest_path), "--policy-report", "--output-format", "json"])
    return cmd


def build_opa_eval_cmd(
    data_path: Path | str,
    input_path: Path | str | None = None,
    query: str = "data.deny",
) -> list[str]:
    """Build an Open Policy Agent (OPA) eval command.

    The query names the `deny` rule alone, so `allow` does not fail the check (#11303).
    """
    cmd = [BIN_OPA, "eval", "--data", str(data_path), "--format", "json"]
    if input_path:
        cmd.extend(["--input", str(input_path)])
    cmd.append(query)
    return cmd


def build_stern_cmd(
    pod_query: str,
    namespace: str | None = None,
    container: str | None = None,
    tail_lines: int | None = None,
    follow: bool = False,
) -> list[str]:
    """Build a Stern multi-pod log streamer command."""
    cmd = [BIN_STERN, pod_query]
    if namespace:
        cmd.extend(["-n", namespace])
    if container:
        cmd.extend(["-c", container])
    if tail_lines is not None:
        cmd.extend(["--tail", str(tail_lines)])
    if not follow:
        cmd.append("--no-follow")
    return cmd


def build_helm_diff_cmd(
    release_name: str,
    chart_path: Path | str,
    namespace: str | None = None,
    values_files: Sequence[Path | str] | None = None,
) -> list[str]:
    """Build a Helm Diff plugin command."""
    cmd = [BIN_HELM, "diff", "upgrade", release_name, str(chart_path)]
    if namespace:
        cmd.extend(["-n", namespace])
    if values_files:
        for v in values_files:
            cmd.extend(["-f", str(v)])
    return cmd


def build_difft_cmd(
    path_a: Path | str,
    path_b: Path | str | None = None,
) -> list[str]:
    """Build a Difftastic structural AST diff command."""
    cmd = [BIN_DIFFT, "--color", "never"]
    cmd.append(str(path_a))
    if path_b:
        cmd.append(str(path_b))
    return cmd


def build_k6_cmd(
    script_path: Path | str,
    vus: int | None = None,
    duration: str | None = None,
    summary_export: Path | str | None = None,
) -> list[str]:
    """Build a k6 load test command."""
    cmd = [BIN_K6, "run", str(script_path)]
    if vus is not None:
        cmd.extend(["--vus", str(vus)])
    if duration is not None:
        cmd.extend(["--duration", duration])
    if summary_export is not None:
        cmd.extend(["--summary-export", str(summary_export)])
    return cmd


def build_dagger_cmd(
    pipeline_path: Path | str,
    function_name: str | None = None,
    args: Sequence[str] | None = None,
) -> list[str]:
    """Build a Dagger pipeline execution command."""
    cmd = [BIN_DAGGER, "call", "-m", str(pipeline_path)]
    if function_name:
        cmd.append(function_name)
    if args:
        cmd.extend(args)
    return cmd


def build_cosign_sign_cmd(
    image: str,
    *,
    key: str | None = None,
    keyless: bool = True,
    upload: bool = True,
    annotations: Sequence[str] | None = None,
) -> list[str]:
    """Build a cosign sign command for container image signing."""
    cmd = [BIN_COSIGN, "sign"]
    if key:
        cmd.extend(["--key", key])
    elif keyless:
        cmd.append("--yes")
    if not upload:
        cmd.append("--upload=false")
    if annotations:
        for annotation in annotations:
            cmd.extend(["-a", annotation])
    cmd.append(image)
    return cmd


def build_cosign_verify_cmd(
    image: str,
    *,
    key: str | None = None,
    cert_identity: str | None = None,
    cert_issuer: str | None = None,
    attestation: bool = False,
    predicate_type: str | None = None,
    insecure_ignore_tlog: bool = False,
) -> list[str]:
    """Build a cosign verify or verify-attestation command."""
    subcmd = "verify-attestation" if attestation else "verify"
    cmd = [BIN_COSIGN, subcmd, "--output", "json"]
    if key:
        cmd.extend(["--key", key])
    if cert_identity:
        cmd.extend(["--certificate-identity", cert_identity])
    if cert_issuer:
        cmd.extend(["--certificate-oidc-issuer", cert_issuer])
    if predicate_type:
        cmd.extend(["--type", predicate_type])
    if insecure_ignore_tlog:
        cmd.append("--insecure-ignore-tlog=true")
    cmd.append(image)
    return cmd
