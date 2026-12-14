"""Record clean scanner runs, runs with findings, and canary outputs in-process (#5083).

Run inside pytest session isolation via the ``record`` marker:

    uv run pytest -m record tests/security/test_scanner_record.py -k scanner

The kube-linter run over the fixture that holds a `.data` folder is recorded on its own, into
`tests/fixtures/scanner_runs/kubelinter_data_ignore_run.json` (#9856):

    uv run pytest -m record tests/security/test_scanner_record.py -k data_folder

The kube-linter builds under that folder are recorded into
`tests/fixtures/scanner_runs/kubelinter_data_ignore_builds.json`:

    uv run pytest -m record tests/security/test_scanner_record.py -k kube_linter_builds
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import Any

from devops_cli.config.commands import BIN_KUBELINTER
from devops_cli.review.rules_pack import RULE_PACK_DIR
from tests.support.refused_programs import REFUSED_STAND_IN_DIRNAME

_CLEAN_RULES = """rules:
  - id: eval-of-input
    languages: [python]
    severity: ERROR
    message: eval of input
    pattern: eval(input())
"""

_CLEAN_TOOLS: tuple[str, ...] = ("semgrep", "gitleaks", "bandit", "osv-scanner")
_FINDINGS_TOOLS: tuple[str, ...] = (
    "gitleaks",
    "pluto",
    "polaris",
    "uv",
    "kubeconform",
    "tflint",
    "trivy",
    "zizmor",
    "kube-linter",
    "ruff",
    "golangci-lint",
)

# The Python file that Ruff scans for its run with findings: an unused import, which Ruff can fix,
# and a blind `except`. The repository's own Ruff hook lints each committed Python file, so the
# recorder writes this file into the copied tree, beside the `pyproject.toml` of the tree.
_RUFF_FINDINGS_FILE = """import os


def load(path, cache):
    try:
        return cache[path]
    except Exception:
        return None
"""
_CANARY_TOOLS: tuple[str, ...] = ("semgrep", "ruff", "bandit", "mypy", "kube-linter", "pluto")


# The version command of a tool that has no `--version` flag, or whose `--version` line does not
# end with the version: kube-linter refuses the flag, and golangci-lint ends the line with a date.
_VERSION_ARGS: dict[str, tuple[str, ...]] = {
    "kube-linter": ("version",),
    "golangci-lint": ("version", "--short"),
}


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
    """Read the last word of the first line that the version command of `tool` prints, or fall
    back to empty string."""
    exe = which_fn(tool)
    if exe is None:
        return ""
    version_args = _VERSION_ARGS.get(tool, ("--version",))
    res = run_fn([exe, *version_args], capture_output=True, text=True, check=False)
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
        "trivy": (
            [
                "trivy",
                "config",
                str(tree / "Dockerfile"),
                "--severity",
                "UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL",
                "--format",
                "json",
                "--quiet",
                "--skip-dirs",
                ".venv",
                "--skip-dirs",
                "**/.venv",
                "--skip-dirs",
                "**/node_modules",
                "--skip-dirs",
                "tests/fixtures",
            ],
            tree,
        ),
        "zizmor": (
            ["zizmor", "--offline", "--no-exit-codes", "--format", "json", str(tree / ".github")],
            tree,
        ),
        "kube-linter": (
            ["kube-linter", "lint", str(tree / "k8s/deploy.yaml"), "--format", "json"],
            tree,
        ),
        "ruff": (
            [
                "ruff",
                "check",
                "--output-format=sarif",
                "--target-version=py314",
                "--extend-select=BLE001",
                str(tree / "app.py"),
            ],
            tree,
        ),
        "golangci-lint": (
            [
                "golangci-lint",
                "run",
                "--output.sarif.path=stdout",
                "--show-stats=false",
                "--default=none",
                "--enable",
                "errcheck",
                "--enable",
                "govet",
                "--enable",
                "staticcheck",
            ],
            tree,
        ),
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
    if tool == "ruff":
        (tree / "app.py").write_text(_RUFF_FINDINGS_FILE, encoding="utf-8")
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


def record_kube_linter_data_folder_run(
    fixtures_root: Path,
    *,
    which_fn: Callable[..., str | None] = shutil.which,
    run_fn: Callable[..., Any] = subprocess.run,
) -> Path:
    """Record one kube-linter run over the fixture that holds a `.data` folder, with the pattern
    that a scan of the folder gives it (#9856).

    The run starts in the fixture folder, as a scan of it does, so kube-linter reads the
    `.kube-linter.yaml` of no repository and runs its default checks. The program is looked up on
    the PATH without the stand-ins of the refused programs (#4439).
    """
    fixture = (fixtures_root / "kubelinter_data_ignore").resolve()
    root = fixture / "root"
    argv = [
        BIN_KUBELINTER,
        "lint",
        str(root),
        "--format",
        "json",
        "--ignore-paths",
        f"{root}/.data/**",
    ]
    real_which = partial(_program_without_stand_ins, which_fn=which_fn)
    exe = real_which(BIN_KUBELINTER) or BIN_KUBELINTER
    res = run_fn([exe, *argv[1:]], cwd=root, capture_output=True, text=True, check=False)
    pairs = ((str(fixture), "{fixture}"),)
    record = {
        "version": _tool_version(BIN_KUBELINTER, run_fn=run_fn, which_fn=real_which),
        "argv": [_sanitize(arg, pairs) for arg in argv],
        "cwd": _sanitize(str(root), pairs),
        "returncode": res.returncode,
        "stdout": _sanitize(res.stdout, pairs),
        "stderr": _sanitize(res.stderr, pairs),
    }
    path = fixtures_root / "scanner_runs" / "kubelinter_data_ignore_run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def record_kube_linter_build_counts(
    fixtures_root: Path,
    *,
    which_fn: Callable[..., str | None] = shutil.which,
    run_fn: Callable[..., Any] = subprocess.run,
) -> Path:
    """Record how many kustomizations kube-linter builds under a `.data` folder, with and without
    the ignore pattern of a scan (#9856).

    A scratch tree holds the `app` folder of the fixture and a `.data/agent/wt1/app` kustomization
    that names a scratch git repository as a `file://` remote base. kube-linter runs twice in a
    private `TMPDIR`. Each run records the `kustomize-*` folders that it leaves there and the
    reports of the `base-app` Deployment, which exists only after the build of the remote base.
    """
    fixture = (fixtures_root / "kubelinter_data_ignore").resolve()
    real_which = partial(_program_without_stand_ins, which_fn=which_fn)
    exe = real_which(BIN_KUBELINTER) or BIN_KUBELINTER
    git = real_which("git") or "git"
    with tempfile.TemporaryDirectory(prefix="kubelinter-builds-") as scratch_name:
        scratch = Path(scratch_name).resolve()
        base = scratch / "base"
        root = scratch / "root"
        base.mkdir()
        shutil.copytree(fixture / "root" / "app", root / "app")
        deploy = (fixture / "root" / "app" / "deploy.yaml").read_text(encoding="utf-8")
        (base / "deploy.yaml").write_text(deploy.replace("root-app", "base-app"), encoding="utf-8")
        (base / "kustomization.yaml").write_text("resources:\n  - deploy.yaml\n", encoding="utf-8")
        worktree = root / ".data" / "agent" / "wt1" / "app"
        worktree.mkdir(parents=True)
        (worktree / "kustomization.yaml").write_text(
            f"resources:\n  - file://{base}\n", encoding="utf-8"
        )
        identity = ["-c", "user.email=dev@example.com", "-c", "user.name=dev"]
        for step in (
            ["init", "-q", "-b", "main", "."],
            ["add", "-A"],
            [*identity, "commit", "-qm", "base"],
        ):
            run_fn([git, *step], cwd=base, capture_output=True, text=True, check=True)
        pairs = ((str(scratch), "{scratch}"),)
        pattern = ["--ignore-paths", f"{root}/.data/**"]
        runs: dict[str, Any] = {}
        for name, extra in (("with_ignore_paths", pattern), ("without_ignore_paths", [])):
            private_tmp = scratch / f"tmp-{name}"
            private_tmp.mkdir()
            argv = [BIN_KUBELINTER, "lint", str(root), "--format", "json", *extra]
            res = run_fn(
                [exe, *argv[1:]],
                cwd=root,
                env={**os.environ, "TMPDIR": str(private_tmp)},
                capture_output=True,
                text=True,
                check=False,
            )
            reports = json.loads(res.stdout or "{}").get("Reports") or []
            runs[name] = {
                "argv": [_sanitize(arg, pairs) for arg in argv],
                "kustomize_folders": len(list(private_tmp.glob("kustomize-*"))),
                "reports": len(reports),
                "base_app_reports": sum(
                    1 for report in reports if report["Object"]["K8sObject"]["Name"] == "base-app"
                ),
            }
    record = {"version": _tool_version(BIN_KUBELINTER, run_fn=run_fn, which_fn=real_which), **runs}
    path = fixtures_root / "scanner_runs" / "kubelinter_data_ignore_builds.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


def _program_without_stand_ins(
    name: str, *, which_fn: Callable[..., str | None] = shutil.which
) -> str | None:
    """The program `name` on the PATH without the stand-ins of the refused programs (#4439)."""
    clean_path = os.pathsep.join(
        part
        for part in os.environ.get("PATH", "").split(os.pathsep)
        if REFUSED_STAND_IN_DIRNAME not in part
    )
    return which_fn(name, path=clean_path)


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
