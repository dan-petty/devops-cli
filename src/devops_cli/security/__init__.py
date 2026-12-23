"""Security tools, reference extractors, and vulnerability lookup integrations."""

from __future__ import annotations

lazy from devops_cli.security.bandit import BanditScanner, run_bandit_scan
lazy from devops_cli.security.base import BaseSecurityScanner, ScanOutcome
lazy from devops_cli.security.gitleaks import GitleaksScanner, run_gitleaks_scan
lazy from devops_cli.security.kubeconform import (
    KubeconformScanner,
    is_kubernetes_manifest,
    run_kubeconform_validation,
)
lazy from devops_cli.security.kubelinter import KubelinterScanner, run_kubelinter_scan
lazy from devops_cli.security.osv_scanner import OsvScanner, run_osv_scan
lazy from devops_cli.security.pluto import PlutoScanner, run_pluto_scan
lazy from devops_cli.security.polaris import PolarisScanner, run_polaris_scan
lazy from devops_cli.security.reference_extractor import (
    deduplicate_network_references,
    extract_network_references,
    is_example_ip,
    is_example_or_invalid_domain,
    is_example_or_invalid_network_target,
    is_example_phone_number,
    is_local_or_reserved_domain,
    is_private_or_local_ip,
    is_public_ip,
    sort_network_references,
)
lazy from devops_cli.security.registry import ScannerRegistry, global_scanner_registry
lazy from devops_cli.security.sanitizer import (
    mask_dict_secrets,
    mask_secrets,
    mask_uri_credentials,
    redact_text,
    sanitize_command_args_for_display,
    sanitize_prompt_boundary_tags,
    sanitize_telemetry_endpoint,
)
lazy from devops_cli.security.semgrep import SemgrepScanner, run_semgrep_scan
lazy from devops_cli.security.tflint import TflintScanner, run_tflint_scan
lazy from devops_cli.security.trivy import TrivyConfigScanner, TrivyScanner, run_trivy_scan
lazy from devops_cli.security.vulnerability_lookup import (
    CloudflareRadarClient,
    OSVClient,
    ShodanInternetDBClient,
)

__all__ = [
    "BanditScanner",
    "BaseSecurityScanner",
    "CloudflareRadarClient",
    "GitleaksScanner",
    "KubeconformScanner",
    "KubelinterScanner",
    "OSVClient",
    "OsvScanner",
    "PlutoScanner",
    "PolarisScanner",
    "ScanOutcome",
    "ScannerRegistry",
    "SemgrepScanner",
    "ShodanInternetDBClient",
    "TflintScanner",
    "TrivyConfigScanner",
    "TrivyScanner",
    "deduplicate_network_references",
    "extract_network_references",
    "global_scanner_registry",
    "is_example_ip",
    "is_example_or_invalid_domain",
    "is_example_or_invalid_network_target",
    "is_example_phone_number",
    "is_kubernetes_manifest",
    "is_local_or_reserved_domain",
    "is_private_or_local_ip",
    "is_public_ip",
    "mask_dict_secrets",
    "mask_secrets",
    "mask_uri_credentials",
    "redact_text",
    "run_bandit_scan",
    "run_gitleaks_scan",
    "run_kubeconform_validation",
    "run_kubelinter_scan",
    "run_osv_scan",
    "run_pluto_scan",
    "run_polaris_scan",
    "run_semgrep_scan",
    "run_tflint_scan",
    "run_trivy_scan",
    "sanitize_command_args_for_display",
    "sanitize_prompt_boundary_tags",
    "sanitize_telemetry_endpoint",
    "sort_network_references",
]
