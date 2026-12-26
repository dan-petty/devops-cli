"""Gitleaks Sub-Millisecond Secret Pre-Filter scanner integration."""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Final

from devops_cli.ai.review_schema import DefectClass, Finding
from devops_cli.config.commands import BIN_GITLEAKS, build_gitleaks_cmd
from devops_cli.config.constants import CONST_REVIEW_SCAN_GITLEAKS_CONFIG
from devops_cli.config.defaults import (
    DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS,
)
from devops_cli.core.repo import _main_checkout_of, find_repo_root, is_ignored_by_git
from devops_cli.exceptions import ConfigurationError
from devops_cli.security.base import (
    BaseSecurityScanner,
    MaterializedTargets,
    ScannerConfigFile,
    ScanOutcome,
    materialize_targets,
)

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import ToolExecutor

logger = logging.getLogger(__name__)

# The private rule file of the hook `gitleaks-domain`, below a checkout or a folder above it.
_PRIVATE_RULE_FILE: Final = Path(".data/gitleaks/domain.toml")


def _parse_single_gitleaks_item(item: dict[str, Any]) -> Finding:
    """Transform raw Gitleaks JSON item into a structured Finding model."""
    rule_id = str(item.get("RuleID") or item.get("Description") or "secret")
    desc = str(item.get("Description") or rule_id)
    file_path = str(item.get("File") or "workspace")
    start_line = item.get("StartLine") or item.get("Line")

    loc = f"{file_path}:{start_line}" if start_line else file_path
    is_critical = any(
        k in rule_id.lower() for k in ("key", "token", "pat", "secret", "password", "cred")
    )
    return Finding(
        severity="CRITICAL" if is_critical else "HIGH",
        location=loc,
        title=f"[GITLEAKS:{rule_id}] {desc}",
        description=f"Gitleaks detected secret rule pattern '{rule_id}' at {loc}: {desc}",
        fix="Remove plaintext credentials from source control and store securely in OS Keyring.",
        confidence_score=None,
        # Every Gitleaks finding is a secret's exposure, whatever words its rule uses.
        category=DefectClass.SECRET_EXPOSURE.value,
    )


def parse_gitleaks_json(data: list[dict[str, Any]]) -> list[Finding]:
    """Parse Gitleaks JSON report into canonical Finding models."""
    return [_parse_single_gitleaks_item(item) for item in data]


def _extract_location_path(location: str) -> Path:
    """Extract normalized Path from canonical location string 'path/file.ext:line' or 'C:\\path\\file.ext:line'."""
    clean_loc = re.sub(r":\d+(?:-\d+)?$", "", location.strip()).replace("\\", "/")
    return Path(clean_loc)


def _is_test_file(path: Path | str) -> bool:
    """Check whether path represents a test file or resides within a test directory."""
    raw = str(path).replace("\\", "/")
    norm_path = Path(raw)
    name = norm_path.name.lower()
    if name.startswith("test_") or name.endswith(("_test.py", "_test.go", "_test.ts", "_test.js")):
        return True
    parts = {p.lower() for p in norm_path.parts}
    return bool({"tests", "test", "__tests__"}.intersection(parts))


def _is_safe_file(path: Path, root: Path | None) -> bool:
    """Validate that path exists, is a regular file, not a symlink, and contained within root."""
    if not path.exists() or not path.is_file() or path.is_symlink():
        return False
    if root is not None:
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                return False
        except OSError:
            return False
    return True


def _resolve_scan_files(target: Path | list[Path], *, ignore_tests: bool = False) -> list[Path]:
    """Resolve flat list of regular non-hidden files from target path or list."""
    if isinstance(target, list):
        candidates = [p for p in target if _is_safe_file(p, find_repo_root(p))]
    elif not target.exists():
        return []
    elif target.is_file():
        candidates = [target] if _is_safe_file(target, find_repo_root(target)) else []
    else:
        root = find_repo_root(target)
        candidates = [
            p
            for p in target.rglob("*")
            if _is_safe_file(p, root) and not is_ignored_by_git(root, p)
        ]
    if ignore_tests:
        return [p for p in candidates if not _is_test_file(p)]
    return candidates


def _resolve_gitleaks_file(raw_file: str, staged: MaterializedTargets) -> str | None:
    """The reviewed file path that `raw_file` refers to, or None if it is an isolation file."""
    clean = Path(raw_file).as_posix().removeprefix("./")
    if clean in ("gitleaks.toml", ".gitleaksignore") or clean.endswith(
        ("/gitleaks.toml", "/.gitleaksignore")
    ):
        return None
    if clean in staged.origins:
        return clean
    for rel_name in staged.origins:
        if clean.endswith("/" + rel_name) or clean == rel_name:
            return rel_name
    return staged.tree_path(clean)


class GitleaksScanner(BaseSecurityScanner):
    """Declarative security scanner adapter for Gitleaks secret detection."""

    name: str = "gitleaks"
    binary_name: str = BIN_GITLEAKS
    gating: ClassVar[bool] = True
    # Gitleaks reads `.gitleaks.toml` from the scanned source and `.gitleaksignore` from its
    # working directory unless each is named.
    isolation_files: ClassVar[tuple[ScannerConfigFile, ...]] = (
        ScannerConfigFile("--config", "gitleaks.toml", CONST_REVIEW_SCAN_GITLEAKS_CONFIG),
        ScannerConfigFile("--gitleaks-ignore-path", ".gitleaksignore", ""),
    )

    def scan(
        self,
        target_path: Any,
        timeout: float = DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS,
        *,
        isolated: bool = False,
        tree: Path | None = None,
        **kwargs: Any,
    ) -> ScanOutcome:
        """Scan a path or a list of files with Gitleaks in one run."""
        if not self._check_binary() and not self._is_dry_run():
            return ScanOutcome(
                "not installed", [], f"Binary '{self.binary_name}' not found on PATH"
            )
        if isinstance(target_path, list):
            files = _resolve_scan_files(target_path, ignore_tests=bool(kwargs.get("ignore_tests")))
            if not files:
                return ScanOutcome("not_applicable", [], "No scannable files in the target list")
            return super().scan(
                files,
                timeout=timeout,
                isolated=True,
                tree=tree,
                _isolated=True,
                **kwargs,
            )
        return super().scan(
            target_path,
            timeout=timeout,
            isolated=isolated,
            tree=tree,
            _isolated=isolated,
            **kwargs,
        )

    def isolated_targets(
        self,
        target_path: Any,
        workdir: Path,
        *,
        tree: Path | None = None,
        **kwargs: Any,
    ) -> Any:
        """A review's targets, linked or copied from `tree` under `workdir`."""
        if not isinstance(target_path, list):
            return target_path
        scan_tree: Path | None = tree
        safe_files = _resolve_scan_files(target_path, ignore_tests=bool(kwargs.get("ignore_tests")))
        if not safe_files:
            return MaterializedTargets({})
        if scan_tree is None:
            scan_tree = find_repo_root(safe_files[0])
            if scan_tree is None:
                common = os.path.commonpath([p.resolve().parent for p in safe_files])
                scan_tree = Path(common)
        return materialize_targets(safe_files, scan_tree, workdir)

    def build_command(
        self,
        target_path: Path | list[Path] | MaterializedTargets,
        no_git: bool = True,
        cwd: Path | None = None,
        _isolated: bool = False,
        **kwargs: Any,
    ) -> list[str]:
        """Build argument command list for invoking Gitleaks."""
        cmd_target: Path | str
        config_path: Path | None = None
        if isinstance(target_path, MaterializedTargets):
            cmd_target = cwd if cwd is not None else "."
        elif isinstance(target_path, list):
            cmd_target = cwd if cwd is not None else (target_path[0] if target_path else ".")
        elif not _isolated and isinstance(target_path, Path) and target_path.is_dir():
            tree_root = cwd if cwd is not None else target_path
            cmd_target = "."
            candidate = tree_root / ".gitleaks.toml"
            if candidate.is_file():
                config_path = candidate
        else:
            cmd_target = target_path
        return build_gitleaks_cmd(cmd_target, no_git=no_git, config_path=config_path)

    def parse_output(
        self, data: Any, target_path: Path | list[Path] | MaterializedTargets
    ) -> list[Finding]:
        """Parse raw Gitleaks JSON findings into Finding models."""
        if not isinstance(data, list):
            return []
        if isinstance(target_path, MaterializedTargets):
            findings: list[Finding] = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                file_name = _resolve_gitleaks_file(str(item.get("File") or ""), target_path)
                if file_name is None:
                    continue
                findings.append(_parse_single_gitleaks_item({**item, "File": file_name}))
            return findings
        return parse_gitleaks_json(data)

    def dry_run_scan(self, target_path: Any, **kwargs: Any) -> list[Finding]:
        """Return simulated Gitleaks findings for dry-run simulation."""
        if isinstance(target_path, MaterializedTargets):
            target_desc = str(next(iter(target_path.origins.values()), "workspace"))
        elif isinstance(target_path, list) and target_path:
            target_desc = str(target_path[0])
        else:
            target_desc = str(target_path)
        return [
            Finding(
                severity="CRITICAL",
                location=f"{target_desc}:1",
                title="[GITLEAKS:simulated-secret] [DRY-RUN] Simulated Secret Detection",
                description="Gitleaks secret pre-filter simulation mode active.",
                fix="Revoke simulated test secret (dry-run mode)",
                confidence_score=None,
            )
        ]


def render_gitleaks_domain_config(domains: Sequence[str]) -> str:
    """Render a standalone Gitleaks TOML config with one rule matching `domains` (#8538, #10002).

    Extends no file and defines no allowlist so `tests/` and archived specs are scanned as well.
    """
    unique = list(dict.fromkeys(d.strip().rstrip(".") for d in domains if d and d.strip()))
    if not unique:
        msg = "At least one non-empty domain is required to render gitleaks domain config"
        raise ConfigurationError(msg)
    escaped = [re.escape(domain) for domain in unique]
    pattern_body = escaped[0] if len(escaped) == 1 else f"(?:{'|'.join(escaped)})"
    regex = f"(?i)(?:^|[^a-z0-9-]){pattern_body}(?:[^a-z0-9-]|$)"
    return (
        'title = "Configured domain check"\n'
        "\n"
        "[[rules]]\n"
        'id = "configured-domain"\n'
        'description = "Configured domain"\n'
        f"regex = '''{regex}'''\n"
    )


def sync_gitleaks_domain_config(workspace_dir: Path, *, dry_run: bool = False) -> str:
    """Write `.data/gitleaks/domain.toml` from configured user domains, or report that the
    `gitleaks-domain` hook check is off (#10002)."""
    from devops_cli.config.settings import load_settings
    from devops_cli.core.dns_names import configured_domains
    from devops_cli.output import write_text_file

    settings = load_settings()
    domains = list(configured_domains(settings).values())
    if settings.domain and settings.domain.strip():
        domains.append(settings.domain.strip().rstrip("."))
    unique_domains = list(dict.fromkeys(domains))
    config_path = workspace_dir / _PRIVATE_RULE_FILE
    if not unique_domains:
        return (
            "Warning: No domain is configured (k8s.domain, cloudflare.domain, or domain); "
            "the gitleaks-domain hook check is off."
        )
    if not dry_run:
        write_text_file(config_path, render_gitleaks_domain_config(unique_domains), mode=0o600)
    return f"Wrote gitleaks-domain hook config at {config_path}"


def find_gitleaks_domain_config(start_path: Path | None = None) -> Path | None:
    """The private rule file that the hook `gitleaks-domain` reads in the checkout at `start_path`,
    or None when it finds none and its domain check does not run (#11657).

    `GITLEAKS_DOMAIN_CONFIG` stands alone when it is set. Else it is `.data/gitleaks/domain.toml` of
    the checkout, of its main checkout, or of the nearest folder above that belongs to the user, as
    in `.pre-commit-config.yaml`. An empty file counts as missing.
    """
    root = find_repo_root(start_path)
    if named := os.environ.get("GITLEAKS_DOMAIN_CONFIG"):
        candidates = [root / named]
    else:
        main = _main_checkout_of(root)
        above = [folder for folder in main.parents if _is_own_file(folder / _PRIVATE_RULE_FILE)]
        candidates = [folder / _PRIVATE_RULE_FILE for folder in (root, main, *above)]
    return next((path for path in candidates if _holds_text(path)), None)


def _is_own_file(path: Path) -> bool:
    """Whether `path` exists and belongs to the user of this process."""
    try:
        return path.stat().st_uid == os.geteuid()
    except OSError:
        return False


def _holds_text(path: Path) -> bool:
    """Whether `path` exists and is not empty."""
    try:
        return path.stat().st_size > 0
    except OSError:
        return False


def run_gitleaks_scan(
    target: Path | list[Path],
    no_git: bool = True,
    ignore_tests: bool = False,
    *,
    isolated: bool = False,
    tree: Path | None = None,
    tool_executor: ToolExecutor | None = None,
) -> ScanOutcome:
    """Execute Gitleaks secret scanner subprocess or fallback pattern scan; `isolated` for a
    review (#972)."""
    if isinstance(target, Path) and target.is_file() and ignore_tests and _is_test_file(target):
        return ScanOutcome("ran", [], "Test file ignored")

    if isinstance(target, list) and ignore_tests:
        target = [p for p in target if not _is_test_file(p)]

    outcome = GitleaksScanner(tool_executor).scan(
        target,
        isolated=isolated,
        no_git=no_git,
        tree=tree,
        ignore_tests=ignore_tests,
    )
    if ignore_tests and outcome.findings:
        filtered = [
            f for f in outcome.findings if not _is_test_file(_extract_location_path(f.location))
        ]
        kept = ScanOutcome(outcome.status, filtered, outcome.reason)
        kept.started_utc, kept.ended_utc = outcome.started_utc, outcome.ended_utc
        return kept
    return outcome
