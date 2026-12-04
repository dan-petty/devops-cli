"""Astral Ruff static Python linter security and review scanner integration (#873)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from devops_cli.ai.review_schema import Finding
from devops_cli.config.commands import BIN_RUFF
from devops_cli.config.constants import (
    CONST_DEFAULT_REVIEW_ADVISORY_RULES,
    CONST_RUFF_CACHE_DIR_ENV,
    CONST_RUFF_CACHE_DIR_NAME,
    CONST_RUFF_CONFIG_FILE_NAMES,
)
from devops_cli.config.defaults import DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS
from devops_cli.security.base import (
    BaseSecurityScanner,
    ScanOutcome,
    ToolCacheDir,
    relativize_scan_path,
    tree_cache_dir,
)
from devops_cli.security.sarif import findings_from_sarif

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import ToolExecutor


def _extract_line_from_location(location: str) -> int | None:
    """Extract line number from location string formatted as path:line or path:start-end."""
    parts = location.rsplit(":", 1)
    if len(parts) < 2:
        return None
    line_part = parts[1].split("-")[0]
    try:
        return int(line_part)
    except ValueError:
        return None


def _extract_path_from_location(location: str) -> str:
    """Extract file path from location string."""
    parts = location.rsplit(":", 1)
    if len(parts) == 2 and any(char.isdigit() for char in parts[1]):
        return parts[0]
    return location


def _finding_rule_id(finding: Finding) -> str:
    """Extract rule ID from finding title formatted as [RULE] ..."""
    if finding.title.startswith("[") and "]" in finding.title:
        return finding.title[1 : finding.title.index("]")]
    return ""


def _is_in_diff_hunks(
    path: str,
    line: int | None,
    diff_hunks: dict[str, list[tuple[int, int]]],
) -> bool:
    """Check if file line falls within any diff hunk for that file."""
    if line is None:
        return False
    hunks = diff_hunks.get(path) or []
    if not hunks:
        hunks = next((h for p, h in diff_hunks.items() if Path(p).name == Path(path).name), [])
    return any(start <= line <= end for start, end in hunks)


def _group_path_review_findings(
    advisory_findings: list[Finding],
) -> list[Finding]:
    """Group path review advisory findings by (rule, file)."""
    groups: dict[tuple[str, str], list[Finding]] = defaultdict(list)
    for f in advisory_findings:
        rule = _finding_rule_id(f)
        path = _extract_path_from_location(f.location)
        groups[(rule, path)].append(f)

    grouped_findings: list[Finding] = []
    for (rule, path), group in sorted(groups.items()):
        lines = [str(_extract_line_from_location(f.location) or 0) for f in group]
        first_line = lines[0] if lines else "1"
        grouped_findings.append(
            Finding(
                severity="LOW",
                location=f"{path}:{first_line}",
                title=f"[{rule}] {len(group)} advisory finding(s) in {path}",
                description=f"Ruff advisory rule {rule} detected {len(group)} occurrence(s) in {path} at line(s): {', '.join(lines)}",
                fix=f"Review and address {rule} advisory warnings in {path}",
                confidence_score=None,
            )
        )
    return grouped_findings


def filter_or_group_advisories(
    findings: list[Finding],
    advisory_rules: Sequence[str] = CONST_DEFAULT_REVIEW_ADVISORY_RULES,
    diff_hunks: dict[str, list[tuple[int, int]]] | None = None,
    *,
    is_branch_or_pr: bool = False,
) -> list[Finding]:
    """Filter advisory rules to diff hunks on PR/branch reviews, or group on path reviews."""
    advisory_set = set(advisory_rules)
    standard_findings: list[Finding] = []
    advisory_findings: list[Finding] = []

    for f in findings:
        rule = _finding_rule_id(f)
        if rule in advisory_set:
            advisory_findings.append(f)
        else:
            standard_findings.append(f)

    if not advisory_findings:
        return standard_findings

    if is_branch_or_pr and diff_hunks:
        kept_advisories = [
            f
            for f in advisory_findings
            if _is_in_diff_hunks(
                _extract_path_from_location(f.location),
                _extract_line_from_location(f.location),
                diff_hunks,
            )
        ]
        return [*standard_findings, *kept_advisories]

    if not is_branch_or_pr:
        grouped = _group_path_review_findings(advisory_findings)
        return [*standard_findings, *grouped]

    return standard_findings


class RuffScanner(BaseSecurityScanner):
    """Declarative security and lint scanner adapter for Astral Ruff."""

    name: str = "ruff"
    binary_name: str = BIN_RUFF
    gating: ClassVar[bool] = True
    # Ruff reads the config file nearest to each file it checks, whatever directory it starts in.
    config_names: ClassVar[tuple[str, ...]] = CONST_RUFF_CONFIG_FILE_NAMES
    config_search_upward: ClassVar[bool] = True

    def __init__(self, tool_executor: ToolExecutor | None = None) -> None:
        super().__init__(tool_executor)
        self._tree: Path | None = None

    def scan(
        self,
        target_path: Any,
        timeout: float = DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS,
        *,
        isolated: bool = False,
        tree: Path | None = None,
        **kwargs: Any,
    ) -> ScanOutcome:
        """Scan as every scanner does, and keep `tree`, the scanned tree, so that each path of a
        finding is relative to it. `build_command` also reads `tree`."""
        self._tree = tree
        return super().scan(target_path, timeout, isolated=isolated, tree=tree, **kwargs)

    def build_command(
        self,
        target_path: Path | list[Path],
        advisory_rules: Sequence[str] = CONST_DEFAULT_REVIEW_ADVISORY_RULES,
        **kwargs: Any,
    ) -> list[str]:
        """Build argument command list for invoking Ruff producing SARIF."""
        from devops_cli.review.canary import (
            parse_requires_python_target_version,
            resolve_ruff_target_version,
        )

        cmd = [self.binary_name, "check", "--output-format=sarif"]
        raw_target_ver = kwargs.get("target_version")
        target_ver = (
            parse_requires_python_target_version(raw_target_ver)
            if isinstance(raw_target_ver, str)
            else resolve_ruff_target_version(kwargs.get("tree"))
        )
        if target_ver:
            cmd.append(f"--target-version={target_ver}")
        if advisory_rules:
            cmd.append(f"--extend-select={','.join(advisory_rules)}")

        if isinstance(target_path, list):
            valid_files = [str(p.resolve()) for p in target_path if p.exists() and p.is_file()]
            if not valid_files:
                return []
            return [*cmd, *valid_files]

        if not target_path.exists():
            return []
        return [*cmd, str(target_path.resolve())]

    def cache_dirs(self, tree: Path) -> tuple[ToolCacheDir, ...]:
        """The Ruff cache of `tree`, outside the tree (#772 Part D, #2096). The scan starts in a new
        scratch directory, which the sandbox binds read-only, so Ruff could keep no cache there,
        and `RUFF_CACHE_DIR` wins over a `cache-dir` that the config of the tree names. Ruff keys its
        entries by the package of each file, so the reviews of one tree share them
        (`tree_cache_dir`)."""
        cache = tree_cache_dir(CONST_RUFF_CACHE_DIR_NAME, tree)
        return (ToolCacheDir(CONST_RUFF_CACHE_DIR_ENV, cache),)

    def parse_output(self, data: Any, target_path: Path | list[Path]) -> list[Finding]:
        """The findings of Ruff's SARIF output. Ruff names each file with an absolute `file` URI,
        so the path of each finding is made relative to the scanned tree. The description and the
        fix of a finding come from its result: the message, and the fix that Ruff offers.

        An empty output is a run with no findings. `findings_from_sarif` raises `SarifError` for
        any other output that is not a SARIF 2.1.0 object, and the scan fails."""
        if isinstance(data, str) and not data.strip():
            return []
        path_of = partial(relativize_scan_path, root=self._tree) if self._tree else None
        return findings_from_sarif(data, path_of=path_of, text_from_result=True)

    def dry_run_scan(self, target_path: Path | list[Path], **kwargs: Any) -> list[Finding]:
        """Return simulated Ruff findings for dry-run validation."""
        target_str = (
            str(target_path[0])
            if isinstance(target_path, list) and target_path
            else str(target_path)
        )
        return [
            Finding(
                severity="MEDIUM",
                location=f"{target_str}:1",
                title="[BLE001] [DRY-RUN] Simulated Ruff blind exception finding",
                description="Ruff static inspection dry-run simulation mode active.",
                fix="Catch specific exception instead of Exception (dry-run mode)",
                confidence_score=None,
            )
        ]


def _infer_ruff_tree(target: Path | list[Path], tree: Path | None) -> Path | None:
    """Resolve candidate project root directory for reading `pyproject.toml`."""
    if tree is not None:
        return tree
    if isinstance(target, Path):
        return target if target.is_dir() else target.parent
    if target:
        first = target[0]
        return first if first.is_dir() else first.parent
    return None


def run_ruff_scan(
    target: Path | list[Path],
    *,
    advisory_rules: Sequence[str] = CONST_DEFAULT_REVIEW_ADVISORY_RULES,
    diff_hunks: dict[str, list[tuple[int, int]]] | None = None,
    is_branch_or_pr: bool = False,
    isolated: bool = False,
    tree: Path | None = None,
    target_version: str | None = None,
    require_version: bool = False,
    tool_executor: ToolExecutor | None = None,
) -> ScanOutcome:
    """Execute Ruff scan producing SARIF findings with advisory rule filtering."""
    from devops_cli.review.canary import (
        parse_requires_python_target_version,
        resolve_ruff_target_version,
    )

    eff_tree = _infer_ruff_tree(target, tree)
    resolved_ver = (
        parse_requires_python_target_version(target_version)
        if target_version is not None
        else resolve_ruff_target_version(eff_tree)
    )
    if resolved_ver is None and (require_version or tree is not None or isolated):
        return ScanOutcome(
            status="coverage_gap",
            findings=[],
            reason="missing requires-python in pyproject.toml",
        )
    scanner = RuffScanner(tool_executor)
    outcome = scanner.scan(
        target,
        isolated=isolated,
        advisory_rules=advisory_rules,
        tree=eff_tree,
        target_version=resolved_ver,
    )
    if outcome.findings:
        filtered = filter_or_group_advisories(
            outcome.findings,
            advisory_rules=advisory_rules,
            diff_hunks=diff_hunks,
            is_branch_or_pr=is_branch_or_pr,
        )
        return ScanOutcome(status=outcome.status, findings=filtered, reason=outcome.reason)
    return outcome
