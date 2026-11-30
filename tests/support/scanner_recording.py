"""Record clean scanner runs, runs with findings, and canary outputs in-process (#5083).

Run inside pytest session isolation via the ``record`` marker:

    uv run pytest -m record tests/security/test_scanner_record.py -k scanner
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from devops_cli.review.rules_pack import RULE_PACK_DIR

_CLEAN_RULES = """rules:
  - id: eval-of-input
    languages: [python]
    severity: ERROR
    message: eval of input
    pattern: eval(input())
"""

_CLEAN_TOOLS: tuple[str, ...] = ("semgrep", "gitleaks", "bandit", "osv-scanner")
_FINDINGS_TOOLS: tuple[str, ...] = ("gitleaks", "pluto", "polaris", "uv", "kubeconform", "tflint")
_CANARY_TOOLS: tuple[str, ...] = ("semgrep", "ruff", "bandit", "mypy", "kube-linter", "pluto")


def _sanitize(text: str, replacements: Sequence[tuple[str, str]]) -> str:
    """Replace machine-specific scratch paths with symbolic placeholders."""
    out = text
    for raw, placeholder in sorted(replacements, key=lambda pair: len(pair[0]), reverse=True):
        if raw:
            out = out.replace(raw, placeholder)
    return out


def _tool_version(
    tool: str,
    *,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> str:
    """Read `<tool> --version` output or fall back to empty string."""
    exe = which_fn(tool)
    if exe is None:
        return ""
    res = run_fn([exe, "--version"], capture_output=True, text=True, check=False)
    line = (res.stdout or res.stderr).strip().splitlines()[0] if (res.stdout or res.stderr) else ""
    parts = line.split()
    return parts[-1] if parts else line


def _record_clean_entry(
    tool: str,
    tree: Path,
    workdir: Path,
    *,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any]:
    """Run one clean scan against `tree/app.py` and sanitize paths."""
    target = tree / "app.py"
    if tool == "semgrep":
        rules = tree / "rules.yaml"
        rules.write_text(_CLEAN_RULES, encoding="utf-8")
        argv = [
            "semgrep",
            "scan",
            "--json",
            "--metrics",
            "off",
            "--disable-version-check",
            "--config",
            str(rules),
            "--config",
            str(RULE_PACK_DIR),
            "--quiet",
            "./app.py",
        ]
        cwd = tree
    elif tool == "gitleaks":
        argv = [
            "gitleaks",
            "dir",
            "--report-format",
            "json",
            "--report-path",
            "-",
            "--redact",
            str(workdir),
        ]
        cwd = workdir
    elif tool == "bandit":
        argv = ["bandit", str(target), "--ignore-nosec", "-q", "-f", "json"]
        cwd = workdir
    else:
        argv = ["osv-scanner", "scan", "source", "--format", "json", "--lockfile", str(target)]
        cwd = workdir

    exe = which_fn(tool) or tool
    res = run_fn([exe, *argv[1:]], cwd=cwd, capture_output=True, text=True, check=False)
    pairs = (
        (str(tree), "{tree}"),
        (str(workdir), "{workdir}"),
        (str(RULE_PACK_DIR), "{rule_pack}"),
    )
    return {
        "version": _tool_version(tool, run_fn=run_fn, which_fn=which_fn),
        "argv": [_sanitize(arg, pairs) for arg in argv],
        "returncode": res.returncode,
        "stdout": _sanitize(res.stdout, pairs),
        "stderr": _sanitize(res.stderr, pairs),
    }


def _findings_command(tool: str, tree: Path, workdir: Path) -> tuple[list[str], Path]:
    """Command and cwd for recording runs with findings against a copied tree."""
    commands: dict[str, tuple[list[str], Path]] = {
        "gitleaks": (
            [
                "gitleaks",
                "dir",
                "--report-format",
                "json",
                "--report-path",
                "-",
                "--redact",
                str(tree / "settings.py"),
            ],
            tree,
        ),
        "pluto": (
            ["pluto", "detect-files", "-d", ".", "-o", "json", "--target-versions", "k8s=v1.33.0"],
            tree / "k8s",
        ),
        "polaris": (
            [
                "polaris",
                "audit",
                "--format",
                "json",
                "--only-show-failed-tests",
                "--log-level",
                "error",
                "--namespace",
                "argocd",
            ],
            workdir,
        ),
        "uv": (["uv", "audit", "--frozen", "--quiet", "--output-format", "json"], tree),
        "kubeconform": (
            [
                "kubeconform",
                "-output",
                "json",
                "-kubernetes-version",
                "master",
                "-strict",
                str(tree / "k8s/app.yaml"),
            ],
            tree / "k8s",
        ),
        "tflint": (["tflint", "--format", "json", "--recursive"], tree),
    }
    return commands[tool]


def _record_findings_entry(
    tool: str,
    scratch: Path,
    tree_base: Path | None,
    *,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> dict[str, Any] | None:
    """Copy committed tree for `tool` if present and record run with sanitized paths."""
    if which_fn(tool) is None:
        return None
    tree = (scratch / f"findings-{tool}-tree").resolve()
    workdir = (scratch / f"findings-{tool}-work").resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    src_tree = (tree_base / tool) if tree_base is not None else None
    if src_tree is not None and src_tree.is_dir():
        shutil.copytree(src_tree, tree)
    else:
        tree.mkdir(parents=True, exist_ok=True)
    (tree / "k8s").mkdir(parents=True, exist_ok=True)
    argv, cwd = _findings_command(tool, tree, workdir)
    exe = which_fn(tool) or tool
    res = run_fn([exe, *argv[1:]], cwd=cwd, capture_output=True, text=True, check=False)
    pairs = ((str(tree), "{tree}"), (str(workdir), "{workdir}"))
    return {
        "version": _tool_version(tool, run_fn=run_fn, which_fn=which_fn),
        "argv": [_sanitize(arg, pairs) for arg in argv],
        "cwd": _sanitize(str(cwd), pairs),
        "returncode": res.returncode,
        "stdout": _sanitize(res.stdout, pairs),
        "stderr": _sanitize(res.stderr, pairs),
    }


def record_scanner_fixtures(
    output_dir: Path,
    *,
    tools: Sequence[str] | None = None,
    tree_base: Path | None = None,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> dict[str, Path]:
    """Record clean runs, finding runs, and canary outputs into `output_dir` (#5083)."""
    selected = (
        set(tools)
        if tools is not None
        else set(_CLEAN_TOOLS) | set(_FINDINGS_TOOLS) | set(_CANARY_TOOLS)
    )
    clean_records: dict[str, Any] = {}
    findings_records: dict[str, Any] = {}
    canary_records: dict[str, Any] = {}

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        clean_tree = root / "tree"
        clean_tree.mkdir()
        (clean_tree / "app.py").write_text('print("hello")\n', encoding="utf-8")
        clean_work = root / "workdir"
        clean_work.mkdir()

        for tool in _CLEAN_TOOLS:
            if tool in selected and which_fn(tool) is not None:
                clean_records[tool] = _record_clean_entry(
                    tool, clean_tree, clean_work, run_fn=run_fn, which_fn=which_fn
                )

        for tool in _FINDINGS_TOOLS:
            if tool in selected:
                entry = _record_findings_entry(
                    tool, root, tree_base, run_fn=run_fn, which_fn=which_fn
                )
                if entry is not None:
                    findings_records[tool] = entry

        for tool in _CANARY_TOOLS:
            if tool in selected and which_fn(tool) is not None:
                canary_records[tool] = {
                    "version": _tool_version(tool, run_fn=run_fn, which_fn=which_fn),
                    "output": "",
                }

    clean_path = output_dir / "scanner_runs" / "recorded_runs.json"
    findings_path = output_dir / "scanner_runs" / "runs_with_findings.json"
    canary_path = output_dir / "review_canary" / "recorded_outputs.json"
    for path, payload in (
        (clean_path, clean_records),
        (findings_path, findings_records),
        (canary_path, canary_records),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return {"clean": clean_path, "findings": findings_path, "canary": canary_path}


def deselect_by_marker(config: Any, items: list[Any], marker: str) -> None:
    """Drop the tests that carry `marker` from `items`, unless `-m` names it (#4007, #5910, #5083)."""
    if marker in config.getoption("-m", ""):
        return
    selected: list[Any] = []
    deselected: list[Any] = []
    for item in items:
        (deselected if item.get_closest_marker(marker) is not None else selected).append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected
