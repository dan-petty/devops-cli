"""Relative link and heading anchor checks with rumdl (`docs` row of `devops ci`, #4899)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from devops_cli.config.constants import (
    CONST_DOCS_CLASS_GENERATED,
    CONST_DOCS_CLASS_HAND_WRITTEN,
    CONST_DOCS_CLASS_PROMPT,
    CONST_DOCS_CLASS_TOOL_GENERATED,
)
from devops_cli.core.repo import list_repo_files
from devops_cli.docs.inventory import documents_of_class
from tests.support.paths import REPO_ROOT

_IN_SCOPE_CLASSES: Final[tuple[str, ...]] = (
    CONST_DOCS_CLASS_HAND_WRITTEN,
    CONST_DOCS_CLASS_PROMPT,
    CONST_DOCS_CLASS_GENERATED,
    CONST_DOCS_CLASS_TOOL_GENERATED,
)
_RUMDL_TIMEOUT_SECONDS: Final[int] = 40
_RULE_CODE_RE: Final[re.Pattern[str]] = re.compile(r"\bMD\d{3}\b")
_EXPECTED_RULES: Final[frozenset[str]] = frozenset({"MD038", "MD051", "MD057"})


def in_scope_documents(root: Path = REPO_ROOT) -> list[Path]:
    """Return the sorted Markdown paths in the four classes plus tracked living specs."""
    specs_root = root / "openspec" / "specs"
    class_docs = {
        path for doc_class in _IN_SCOPE_CLASSES for path in documents_of_class(root, doc_class)
    }
    living_specs = {
        path
        for path in list_repo_files(root)
        if path.suffix == ".md" and path.is_relative_to(specs_root)
    }
    return sorted(class_docs | living_specs)


def _resolve_rumdl_binary() -> str:
    venv_rumdl = Path(sys.executable).parent / "rumdl"
    if venv_rumdl.is_file():
        return str(venv_rumdl)
    return shutil.which("rumdl") or "rumdl"


def run_rumdl_check(
    paths: Sequence[Path],
    *,
    cwd: Path,
    config_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run `rumdl check` over `paths` inside `cwd`."""
    cmd = [_resolve_rumdl_binary(), "check"]
    if config_path is not None:
        cmd.extend(["--config", str(config_path)])
    cmd.extend(str(path) for path in paths)
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        timeout=_RUMDL_TIMEOUT_SECONDS,
    )


def check_rumdl_reports_each_defect() -> None:
    """Prove `.rumdl.toml` reports MD038, MD051 (same-file & cross-file), and MD057, and no other rule."""
    with tempfile.TemporaryDirectory() as scratch:
        scratch_dir = Path(scratch)
        config_copy = scratch_dir / ".rumdl.toml"
        config_copy.write_text(
            (REPO_ROOT / ".rumdl.toml").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (scratch_dir / "target.md").write_text(
            "# Target\n\n## Present Section\n",
            encoding="utf-8",
        )
        long_line = " ".join(["word"] * 30)
        (scratch_dir / "source.md").write_text(
            "# Source\n\n"
            "## Local Heading\n\n"
            f"{long_line}\n\n"
            "- `x `\n"
            "- [dead file](missing.md)\n"
            "- [bad cross fragment](target.md#missing-anchor)\n"
            "- [bad same anchor](#nowhere-heading)\n",
            encoding="utf-8",
        )
        proc = run_rumdl_check(
            [Path("source.md"), Path("target.md")],
            cwd=scratch_dir,
            config_path=config_copy,
        )
    output = f"{proc.stdout}\n{proc.stderr}"
    rules = set(_RULE_CODE_RE.findall(output))
    assert proc.returncode != 0, f"Expected rumdl failure on planted defects, got 0:\n{output}"
    assert rules == _EXPECTED_RULES, f"Expected rules {_EXPECTED_RULES}, got {rules}:\n{output}"
    for token in ("missing.md", "missing-anchor", "nowhere-heading"):
        assert token in output, f"Expected defect {token!r} in rumdl output:\n{output}"


def check_in_scope_documents() -> None:
    """Assert `rumdl check` reports zero link or anchor findings across the four classes."""
    docs = [path.relative_to(REPO_ROOT) for path in in_scope_documents(REPO_ROOT)]
    proc = run_rumdl_check(docs, cwd=REPO_ROOT, config_path=REPO_ROOT / ".rumdl.toml")
    output = f"{proc.stdout}\n{proc.stderr}"
    assert proc.returncode == 0, f"rumdl found link/anchor issues:\n{output}"


def main(argv: list[str] | None = None) -> int:
    """Run all `rumdl_links` gate checks and return 1 if any fail."""
    checks = (check_rumdl_reports_each_defect, check_in_scope_documents)
    failures: list[tuple[str, AssertionError]] = []
    for check in checks:
        try:
            check()
        except AssertionError as exc:
            failures.append((check.__name__, exc))
    for name, exc in failures:
        print(f"FAIL rumdl-links::{name}: {exc}", file=sys.stderr)
    print(f"rumdl-links: {len(checks)} cases, {len(failures)} failed")
    return 1 if failures else 0
