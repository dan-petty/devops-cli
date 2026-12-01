"""Review tool version resolution and expected-output canary gate (#1143).

Runs each review tool at the project's declared language and platform versions and verifies
that its output on a canary fixture matches the recorded expected `(rule, line)` set before
its findings count in a review. A canary starts its tool through the `ToolExecutor` that it gets,
as a scan does (#1978).
"""

from __future__ import annotations

import functools
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import sys
import sysconfig
import tempfile
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from devops_cli.config.commands import (
    BIN_BANDIT,
    BIN_GOLANGCI_LINT,
    BIN_KUBELINTER,
    BIN_MYPY,
    BIN_PLUTO,
    BIN_RUFF,
    BIN_SEMGREP,
    build_semgrep_cmd,
)
from devops_cli.config.constants import (
    CONST_CANARY_DOCKERFILE_SOURCE,
    CONST_CANARY_EXPECTED_RESULTS,
    CONST_CANARY_GOLANGCI_LINT_GOMOD,
    CONST_CANARY_GOLANGCI_LINT_SOURCE,
    CONST_CANARY_MANIFEST_YAML,
    CONST_CANARY_PYTHON_SOURCE,
    CONST_CANARY_SEMGREP_PROBES_YAML,
    CONST_CANARY_TOOLS,
    CONST_CANARY_WORKDIR_PREFIX,
    CONST_GO_BUILD_CACHE_ENV,
    CONST_GO_NO_FETCH_ENV,
    CONST_GOLANGCI_LINT_CACHE_ENV,
    CONST_MYPY_CACHE_DIR_ENV,
    CONST_MYPY_CANARY_CACHE_DIR_NAME,
    CONST_REVIEW_CONFIG_FILE,
    CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG,
    CONST_TOOL_DIGEST_UNAVAILABLE,
    CONST_TOOL_VERSION_UNKNOWN,
)
from devops_cli.config.metadata import get_project_python_target, get_project_python_version

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import ToolExecutor, ToolRequest, ToolResult

_PYTHON_VERSION_RE = re.compile(r"(?:py)?(\d+)\.?(\d+)")
_MYPY_ERROR_LINE_RE = re.compile(
    r"^[^:\n]+:(?P<line>\d+)(?::\d+)?: error: .+?\s+\[(?P<code>[^\]]+)\]\s*$"
)


class CanaryCacheKey(NamedTuple):
    """Cache key identifying a single tool canary configuration (#1143)."""

    tool: str
    version: str
    binary_sha: str
    language_version: str
    ruleset_digest: str


class CanaryResult(NamedTuple):
    """Outcome of evaluating a tool's output against its expected `(rule, line)` set."""

    tool: str
    passed: bool
    actual: frozenset[tuple[str, int]]
    expected: frozenset[tuple[str, int]]
    cache_key: CanaryCacheKey

    @property
    def status(self) -> str:
        """Return `'passed'` when the canary gate matched, otherwise `'canary-failed'`."""
        return "passed" if self.passed else "canary-failed"


_CANARY_CACHE: dict[CanaryCacheKey, CanaryResult] = {}


def clear_canary_cache() -> None:
    """Clear all cached canary results."""
    _CANARY_CACHE.clear()
    _hash_binary_path.cache_clear()
    _python_tool_identity.cache_clear()
    _program_identity.cache_clear()


def get_canary_cache() -> dict[CanaryCacheKey, CanaryResult]:
    """Return a shallow copy of the active canary result cache."""
    return dict(_CANARY_CACHE)


# ── Project Version Resolution ───────────────────────────────────────────────


def _load_pyproject_toml(tree: Path | None) -> dict[str, Any]:
    """Read and parse `pyproject.toml` from `tree`, returning an empty dict when absent."""
    if tree is None:
        return {}
    candidate = tree / "pyproject.toml" if tree.is_dir() else tree.parent / "pyproject.toml"
    if not candidate.is_file():
        return {}
    try:
        return tomllib.loads(candidate.read_text(encoding="utf-8"))
    except OSError, tomllib.TOMLDecodeError:
        return {}


def parse_requires_python_target_version(requires_python: str | None) -> str | None:
    """Convert a `requires-python` specifier (e.g. `>=3.14`) to Ruff `--target-version` (`py314`)."""
    if not requires_python or not isinstance(requires_python, str):
        return None
    cleaned = requires_python.strip()
    if re.fullmatch(r"py\d{2,3}", cleaned):
        return cleaned
    match = _PYTHON_VERSION_RE.search(cleaned)
    if not match:
        return None
    return f"py{match.group(1)}{match.group(2)}"


def resolve_ruff_target_version(
    tree: Path | None = None,
    pyproject_data: Mapping[str, Any] | None = None,
) -> str | None:
    """Resolve Ruff target version (`pyXY`) from `[project].requires-python` in `pyproject.toml`."""
    data = pyproject_data if pyproject_data is not None else _load_pyproject_toml(tree)
    project_tbl = data.get("project")
    if not isinstance(project_tbl, Mapping):
        return None
    raw_req = project_tbl.get("requires-python")
    return parse_requires_python_target_version(raw_req if isinstance(raw_req, str) else None)


def resolve_mypy_python_version(
    tree: Path | None = None,
    pyproject_data: Mapping[str, Any] | None = None,
) -> str | None:
    """Resolve mypy `python_version` (`X.Y`) from `[tool.mypy].python_version` in `pyproject.toml`."""
    data = pyproject_data if pyproject_data is not None else _load_pyproject_toml(tree)
    tool_tbl = data.get("tool")
    if not isinstance(tool_tbl, Mapping):
        return None
    mypy_tbl = tool_tbl.get("mypy")
    if not isinstance(mypy_tbl, Mapping):
        return None
    raw_ver = mypy_tbl.get("python_version")
    if isinstance(raw_ver, (str, int, float)):
        ver_str = str(raw_ver).strip()
        if re.fullmatch(r"\d+\.\d+", ver_str):
            return ver_str
    return None


def normalize_kubernetes_version(raw_version: str | None) -> str | None:
    """Normalize a Kubernetes version string to Pluto's `vX.Y(.Z)` semver format."""
    if not raw_version or not isinstance(raw_version, str):
        return None
    cleaned = raw_version.strip()
    if not cleaned:
        return None
    if cleaned.startswith("k8s="):
        cleaned = cleaned.removeprefix("k8s=").strip()
    if not cleaned:
        return None
    return cleaned if cleaned.startswith("v") else f"v{cleaned}"


def resolve_review_kubernetes_version(
    review_config: Mapping[str, Any] | None = None,
    tree: Path | None = None,
) -> str | None:
    """Resolve `review.kubernetes_version` from `.devops/review.toml`."""
    cfg: Mapping[str, Any] = review_config or {}
    if not cfg and tree is not None:
        base = tree if tree.is_dir() else tree.parent
        cfg_path = base / CONST_REVIEW_CONFIG_FILE
        if cfg_path.is_file():
            try:
                cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
            except OSError, tomllib.TOMLDecodeError:
                cfg = {}

    raw = cfg.get("kubernetes_version")
    if not raw and isinstance(cfg.get("review"), Mapping):
        raw = cfg["review"].get("kubernetes_version")
    return normalize_kubernetes_version(raw if isinstance(raw, str) else None)


# ── Canary Output Parsers ────────────────────────────────────────────────────


def _load_json_dict(raw_output: str | Mapping[str, Any]) -> dict[str, Any]:
    """Coerce raw string or mapping output into a dictionary."""
    if isinstance(raw_output, Mapping):
        return dict(raw_output)
    if not isinstance(raw_output, str) or not raw_output.strip():
        return {}
    try:
        loaded = json.loads(raw_output)
        return loaded if isinstance(loaded, dict) else {}
    except json.JSONDecodeError:
        return {}


def _parse_semgrep_canary(raw_output: str | Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    """Extract `(rule_id, line)` pairs from Semgrep JSON output."""
    payload = _load_json_dict(raw_output)
    pairs: set[tuple[str, int]] = set()
    for item in payload.get("results") or ():
        if not isinstance(item, Mapping):
            continue
        check_id = str(item.get("check_id") or "")
        rule_id = check_id.rsplit(".", 1)[-1] if "canary-pep758-" in check_id else check_id
        start = item.get("start")
        line = start.get("line") if isinstance(start, Mapping) else item.get("line")
        if rule_id and isinstance(line, int):
            pairs.add((rule_id, line))
    return frozenset(pairs)


def _parse_sarif_canary(raw_output: str | Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    """Extract `(rule_id, line)` pairs from SARIF 2.1.0 output."""
    payload = _load_json_dict(raw_output)
    runs = payload.get("runs")
    if not isinstance(runs, list) or not runs or not isinstance(runs[0], Mapping):
        return frozenset()
    pairs: set[tuple[str, int]] = set()
    for res in runs[0].get("results") or ():
        if not isinstance(res, Mapping):
            continue
        rule_id = str(res.get("ruleId") or "")
        locs = res.get("locations")
        line = None
        if isinstance(locs, list) and locs and isinstance(locs[0], Mapping):
            phys = locs[0].get("physicalLocation")
            if isinstance(phys, Mapping) and isinstance(phys.get("region"), Mapping):
                line = phys["region"].get("startLine")
        if rule_id and isinstance(line, int):
            pairs.add((rule_id, line))
    return frozenset(pairs)


def _parse_bandit_canary(raw_output: str | Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    """Extract `(test_id, line_number)` pairs from Bandit JSON output."""
    payload = _load_json_dict(raw_output)
    pairs: set[tuple[str, int]] = set()
    for item in payload.get("results") or ():
        if not isinstance(item, Mapping):
            continue
        rule_id = str(item.get("test_id") or "")
        line = item.get("line_number")
        if rule_id and isinstance(line, int):
            pairs.add((rule_id, line))
    return frozenset(pairs)


def _parse_mypy_canary(raw_output: str | Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    """Extract `(error_code, line)` pairs from mypy console output."""
    text = raw_output if isinstance(raw_output, str) else str(raw_output.get("output", ""))
    pairs: set[tuple[str, int]] = set()
    for raw_line in text.splitlines():
        match = _MYPY_ERROR_LINE_RE.match(raw_line.strip())
        if match:
            pairs.add((match.group("code"), int(match.group("line"))))
    return frozenset(pairs)


def _find_manifest_line(needle: str) -> int:
    """Find 1-indexed line of `needle` in `CONST_CANARY_MANIFEST_YAML`."""
    for idx, line in enumerate(CONST_CANARY_MANIFEST_YAML.splitlines(), start=1):
        if needle in line:
            return idx
    return 1


def _parse_kubelinter_canary(raw_output: str | Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    """Extract `(check, line)` pairs from kube-linter JSON output."""
    payload = _load_json_dict(raw_output)
    pairs: set[tuple[str, int]] = set()
    for report in payload.get("Reports") or ():
        if not isinstance(report, Mapping):
            continue
        check = str(report.get("Check") or "")
        line = report.get("line")
        if not isinstance(line, int):
            line = _find_manifest_line(
                "privileged: true" if check == "privileged-container" else check
            )
        if check:
            pairs.add((check, line))
    return frozenset(pairs)


def _parse_pluto_canary(raw_output: str | Mapping[str, Any]) -> frozenset[tuple[str, int]]:
    """Extract `(api_version, line)` pairs from Pluto JSON output."""
    payload = _load_json_dict(raw_output)
    pairs: set[tuple[str, int]] = set()
    for item in payload.get("items") or ():
        if not isinstance(item, Mapping):
            continue
        raw_api = item.get("api")
        api: Mapping[str, Any] = raw_api if isinstance(raw_api, Mapping) else {}
        version = str(item.get("apiVersion") or api.get("version") or "")
        line = item.get("line")
        if not isinstance(line, int):
            line = _find_manifest_line(f"apiVersion: {version}") if version else 1
        if version:
            pairs.add((version, line))
    return frozenset(pairs)


_CANARY_OUTPUT_PARSERS: dict[
    str, Callable[[str | Mapping[str, Any]], frozenset[tuple[str, int]]]
] = {
    "semgrep": _parse_semgrep_canary,
    "ruff": _parse_sarif_canary,
    "bandit": _parse_bandit_canary,
    "mypy": _parse_mypy_canary,
    "kube-linter": _parse_kubelinter_canary,
    "pluto": _parse_pluto_canary,
    "golangci-lint": _parse_sarif_canary,
}


def parse_canary_output(
    tool: str,
    raw_output: str | Mapping[str, Any],
) -> frozenset[tuple[str, int]]:
    """Parse raw canary output for `tool` into a frozenset of `(rule, line)` tuples."""
    parser = _CANARY_OUTPUT_PARSERS.get(tool.lower())
    if parser is None:
        return frozenset()
    return parser(raw_output)


# ── Canary Fixtures, Metadata & Execution ────────────────────────────────────


def materialize_canary_fixtures(workdir: Path) -> dict[str, Path]:
    """Write the canary Python, Go, manifest, Dockerfile, and probe fixtures into `workdir`."""
    workdir.mkdir(parents=True, exist_ok=True)
    files = {
        "python": workdir / "canary.py",
        "semgrep_probes": workdir / "semgrep_probes.yaml",
        "manifest": workdir / "manifest.yaml",
        "dockerfile": workdir / "Dockerfile",
        "go_mod": workdir / "go.mod",
        "go": workdir / "canary.go",
        "golangci_config": workdir / ".golangci.yml",
    }
    files["python"].write_text(CONST_CANARY_PYTHON_SOURCE, encoding="utf-8")
    files["semgrep_probes"].write_text(CONST_CANARY_SEMGREP_PROBES_YAML, encoding="utf-8")
    files["manifest"].write_text(CONST_CANARY_MANIFEST_YAML, encoding="utf-8")
    files["dockerfile"].write_text(CONST_CANARY_DOCKERFILE_SOURCE, encoding="utf-8")
    files["go_mod"].write_text(CONST_CANARY_GOLANGCI_LINT_GOMOD, encoding="utf-8")
    files["go"].write_text(CONST_CANARY_GOLANGCI_LINT_SOURCE, encoding="utf-8")
    files["golangci_config"].write_text(CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG, encoding="utf-8")
    return files


_TOOL_BINARIES: dict[str, str] = {
    "semgrep": BIN_SEMGREP,
    "ruff": BIN_RUFF,
    "bandit": BIN_BANDIT,
    "mypy": BIN_MYPY,
    "kube-linter": BIN_KUBELINTER,
    "pluto": BIN_PLUTO,
    "golangci-lint": BIN_GOLANGCI_LINT,
}


@functools.lru_cache(maxsize=32)
def _hash_binary_path(resolved_path: str) -> str:
    """Compute SHA-256 hex digest of a binary on disk."""
    try:
        return hashlib.sha256(Path(resolved_path).read_bytes()).hexdigest()
    except OSError:
        return CONST_TOOL_DIGEST_UNAVAILABLE


def _site_directories(scripts: Path) -> list[str]:
    """The site-packages directories of the environment whose scripts directory is `scripts`, as
    `sysconfig` lays them out: a virtual environment of an image, a `uv tool` or pipx
    environment, the `.venv` of a project, or a user or system prefix such as `/usr/local`."""
    prefix = str(scripts.parent)
    layout = {"base": prefix, "platbase": prefix}
    return sorted({sysconfig.get_path(key, "venv", vars=layout) for key in ("purelib", "platlib")})


def _launcher_distribution(launcher: Path) -> importlib.metadata.Distribution | None:
    """The installed distribution that wrote `launcher` from one of its console scripts, or None
    for a program that no console script wrote, such as a native binary.

    The launcher runs the interpreter of the environment whose scripts directory holds it, so the
    distribution is found in the site-packages directories of that environment.
    """
    for dist in importlib.metadata.distributions(path=_site_directories(launcher.parent)):
        if dist.entry_points.select(group="console_scripts", name=launcher.name):
            return dist
    return None


def _distribution_digest(dist: importlib.metadata.Distribution, scripts: Path) -> str:
    """The SHA-256 of the files that the `RECORD` of `dist` lists with their hashes, less the
    launcher scripts that the installer wrote from its console scripts into `scripts`, the
    resolved scripts directory of the environment.

    A launcher holds the path of its interpreter, so it differs from one environment to the next
    while the package is the same. The digest uses the hashes that the installer wrote, sorted by
    path. It reads the metadata of the distribution and no file of the package. It is
    `unavailable` when `dist` has no `RECORD`.
    """
    launchers = {entry.name for entry in dist.entry_points.select(group="console_scripts")}
    rows = sorted(
        f"{path},{path.hash.mode}={path.hash.value}"
        for path in dist.files or ()
        if path.hash is not None
        and not (
            path.name in launchers and Path(str(dist.locate_file(path))).resolve().parent == scripts
        )
    )
    if not rows:
        return CONST_TOOL_DIGEST_UNAVAILABLE
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


@functools.lru_cache(maxsize=32)
def _python_tool_identity(resolved_path: str) -> tuple[str, str] | None:
    """The version and the digest of the distribution that wrote the launcher at
    `resolved_path`, or None for a program that no console script wrote."""
    launcher = Path(resolved_path)
    dist = _launcher_distribution(launcher)
    if dist is None:
        return None
    return dist.version, _distribution_digest(dist, launcher.parent)


@functools.lru_cache(maxsize=32)
def _program_identity(program: str, tool: str) -> tuple[str, str]:
    """The version and the digest of what runs when the program at the absolute path `program`
    starts `tool`, as an interpreter runs `python -m mypy`.

    The tool is the distribution named `tool` in the environment whose scripts directory holds
    the program, by the path of the program and not by the file that a link of it leads to. The
    `python` of a `.venv` is a link to the interpreter it was made from, and only the path of the
    link finds the `.venv`. With no such distribution, the program itself runs: its digest is the
    digest of its file, and its version is `unknown` (#4388).
    """
    scripts = Path(program).parent
    found = importlib.metadata.distributions(name=tool, path=_site_directories(scripts))
    dist = next(iter(found), None)
    if dist is not None:
        return dist.version, _distribution_digest(dist, scripts.resolve())
    return CONST_TOOL_VERSION_UNKNOWN, _hash_binary_path(os.path.realpath(program))


def resolve_tool_binary(tool: str) -> Path | None:
    """Where `tool`'s program is: on PATH, or beside the running interpreter for ruff, bandit and
    mypy, which a virtual environment installs there. None when the host has none."""
    norm = tool.lower()
    bin_name = _TOOL_BINARIES.get(norm, norm)
    found = shutil.which(bin_name)
    if not found and norm in ("ruff", "bandit", "mypy"):
        candidate = Path(sys.executable).parent / bin_name
        found = str(candidate) if candidate.is_file() else None
    return Path(found).resolve() if found else None


def resolve_tool_version_and_sha(tool: str, program: Path | None = None) -> tuple[str, str]:
    """The version of `tool` and the SHA-256 of what runs when it starts.

    A Python tool, such as Bandit or Semgrep, starts from a launcher script that its installer
    wrote from a console script. Its version and digest name the installed distribution that wrote
    the launcher (`_distribution_digest`). Any other program is named by the digest of its file,
    at the version of the distribution of that name in this environment, else `unknown`: no pin
    names a version (#4388). The digest is `unavailable` when the host has no such program.

    A tool that starts from a `program` the PATH does not name, as mypy starts from the
    interpreter of a `.venv`, is named by the distribution of the tool in the environment of the
    program (`_program_identity`).
    """
    norm = tool.lower()
    if program is not None:
        return _program_identity(os.path.abspath(program), norm)
    binary = resolve_tool_binary(norm)
    if binary is not None and (identity := _python_tool_identity(str(binary))) is not None:
        return identity
    try:
        version = importlib.metadata.version(norm)
    except importlib.metadata.PackageNotFoundError:
        version = CONST_TOOL_VERSION_UNKNOWN
    return version, _hash_binary_path(str(binary)) if binary else CONST_TOOL_DIGEST_UNAVAILABLE


def _default_ruleset_digest(tool: str) -> str:
    """Compute ruleset digest for `tool`'s canary probe configuration."""
    norm = tool.lower()
    if norm == "semgrep":
        payload = CONST_CANARY_SEMGREP_PROBES_YAML
    elif norm == "golangci-lint":
        payload = CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG
    else:
        payload = f"{norm}:canary-v1"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _semgrep_canary_arguments(_workdir: Path, _lang_ver: str) -> list[str]:
    return build_semgrep_cmd(["canary.py"], ["semgrep_probes.yaml"])[1:]


def _ruff_canary_arguments(_workdir: Path, lang_ver: str) -> list[str]:
    target_ver = (
        lang_ver
        if lang_ver.startswith("py")
        else (parse_requires_python_target_version(lang_ver) or get_project_python_target())
    )
    # No cache: Ruff keys its entries by the package of each file, and the canary file is in a
    # new scratch directory in each run, so an entry would never be read again (#2096).
    return [
        "check",
        "--isolated",
        "--no-cache",
        "--output-format=sarif",
        f"--target-version={target_ver}",
        "--select=B006",
        "canary.py",
    ]


def _bandit_canary_arguments(_workdir: Path, _lang_ver: str) -> list[str]:
    return ["--ignore-nosec", "-q", "--severity-level", "medium", "-f", "json", "canary.py"]


def _mypy_canary_arguments(_workdir: Path, lang_ver: str) -> list[str]:
    py_ver = lang_ver.removeprefix("py") if lang_ver else get_project_python_version()
    if "." not in py_ver and len(py_ver) >= 2:
        py_ver = f"{py_ver[0]}.{py_ver[1:]}"
    return ["-I", "-m", "mypy", f"--python-version={py_ver}", "--no-error-summary", "canary.py"]


def _kubelinter_canary_arguments(_workdir: Path, _lang_ver: str) -> list[str]:
    return [
        "lint",
        "manifest.yaml",
        "--format",
        "json",
        "--include",
        "privileged-container",
        "--do-not-auto-add-defaults",
    ]


def _pluto_canary_arguments(_workdir: Path, lang_ver: str) -> list[str]:
    k8s_ver = normalize_kubernetes_version(lang_ver) or "v1.37.1"
    return ["detect", "manifest.yaml", "-o", "json", "--target-versions", f"k8s={k8s_ver}"]


def _golangci_lint_canary_arguments(_workdir: Path, _lang_ver: str) -> list[str]:
    return [
        "run",
        "--output.sarif.path=stdout",
        "--show-stats=false",
        "--config",
        ".golangci.yml",
        "--default=none",
        "--enable",
        "govet",
        "canary.go",
    ]


# The arguments of each tool on its canary fixture, and the fixture it reads, by its file name.
_CANARY_ARGUMENT_BUILDERS: dict[str, tuple[Callable[[Path, str], list[str]], str]] = {
    "semgrep": (_semgrep_canary_arguments, "canary.py"),
    "ruff": (_ruff_canary_arguments, "canary.py"),
    "bandit": (_bandit_canary_arguments, "canary.py"),
    "mypy": (_mypy_canary_arguments, "canary.py"),
    "kube-linter": (_kubelinter_canary_arguments, "manifest.yaml"),
    "pluto": (_pluto_canary_arguments, "manifest.yaml"),
    "golangci-lint": (_golangci_lint_canary_arguments, "canary.go"),
}


def _canary_program(tool: str) -> Path | None:
    """The program that starts the canary of `tool`, when the PATH of the host does not name it:
    the interpreter that runs devops-cli, for mypy, which runs as `python -I -m mypy`."""
    return Path(sys.executable) if tool == BIN_MYPY else None


def _canary_request_io(
    norm: str, workdir: Path
) -> tuple[tuple[Path, ...], tuple[Path, ...], tuple[Path, ...], dict[str, str]]:
    """Return `(config_files, ruleset_files, writable_dirs, env)` for a canary `ToolRequest`."""
    if norm == "semgrep":
        return (), (workdir / "semgrep_probes.yaml",), (), {}
    if norm == BIN_MYPY:
        cache = workdir / CONST_MYPY_CANARY_CACHE_DIR_NAME
        cache.mkdir(exist_ok=True)
        return (), (), (cache,), {CONST_MYPY_CACHE_DIR_ENV: str(cache)}
    if norm == BIN_GOLANGCI_LINT:
        go_cache = workdir / "go-build"
        lint_cache = workdir / "golangci-lint-cache"
        go_cache.mkdir(exist_ok=True)
        lint_cache.mkdir(exist_ok=True)
        env = {
            CONST_GO_BUILD_CACHE_ENV: str(go_cache),
            CONST_GOLANGCI_LINT_CACHE_ENV: str(lint_cache),
            **dict(CONST_GO_NO_FETCH_ENV),
        }
        return (workdir / ".golangci.yml",), (), (go_cache, lint_cache), env
    return (), (), (), {}


def build_canary_request(
    tool: str,
    workdir: Path,
    *,
    language_version: str = "",
) -> ToolRequest:
    """The request that runs `tool` on its canary fixture in `workdir`.

    The tool starts in `workdir` and names its fixture by its file name. The Semgrep probes are
    the ruleset of the Semgrep canary. The tool gets the limits of its scans. Mypy writes its cache
    in a directory of `workdir`, which this makes. The sandbox binds `workdir` read-only, so the
    request names that directory through `MYPY_CACHE_DIR` and as writable (#2096).
    """
    from devops_cli.security.tool_executor import ToolLimits, ToolRequest

    norm = tool.lower()
    builder = _CANARY_ARGUMENT_BUILDERS.get(norm)
    if builder is None:
        raise ValueError(f"Unsupported canary tool: {tool}")
    arguments, fixture = builder
    config_files, ruleset_files, writable_dirs, env = _canary_request_io(norm, workdir)
    return ToolRequest(
        tool=norm,
        program=_canary_program(norm),
        arguments=tuple(arguments(workdir, language_version)),
        workdir=workdir,
        targets=(workdir / fixture,),
        config_files=config_files,
        ruleset_files=ruleset_files,
        writable_dirs=writable_dirs,
        env=env,
        limits=ToolLimits.for_tool(norm),
    )


def _canary_output(tool: str, result: ToolResult) -> str:
    """What the canary of `tool` reads from its run: mypy prints its errors on both streams."""
    if tool == BIN_MYPY:
        return result.stdout + result.stderr
    return result.stdout


def evaluate_canary_gate(
    tool: str,
    raw_output: str | Mapping[str, Any],
    *,
    cache_key: CanaryCacheKey | None = None,
) -> CanaryResult:
    """Evaluate `raw_output` for `tool` against `CONST_CANARY_EXPECTED_RESULTS`."""
    norm = tool.lower()
    expected = CONST_CANARY_EXPECTED_RESULTS.get(norm, frozenset())
    actual = parse_canary_output(norm, raw_output)
    passed = actual == expected and bool(expected)
    eff_key = cache_key or CanaryCacheKey(
        tool=norm,
        version="recorded",
        binary_sha="recorded",
        language_version="default",
        ruleset_digest=_default_ruleset_digest(norm),
    )
    return CanaryResult(
        tool=norm,
        passed=passed,
        actual=actual,
        expected=expected,
        cache_key=eff_key,
    )


def run_tool_canary(
    tool: str,
    *,
    version: str | None = None,
    binary_sha: str | None = None,
    language_version: str = "",
    ruleset_digest: str | None = None,
    tool_executor: ToolExecutor | None = None,
    use_cache: bool = True,
) -> CanaryResult:
    """Run the canary for `tool` once per `(tool, version, binary_sha, language_version, ruleset_digest)`.

    The canary starts its tool through `tool_executor`, and without one in the sandbox, as a scan
    of a review does. A review gives it the executor of its scans. The run succeeded when the
    canary passed.
    """
    from devops_cli.security.tool_executor import SandboxToolExecutor

    norm = tool.lower()
    det_ver, det_sha = resolve_tool_version_and_sha(norm, _canary_program(norm))
    eff_ver = version if version is not None else det_ver
    eff_sha = binary_sha if binary_sha is not None else det_sha
    eff_lang = language_version or "default"
    eff_digest = ruleset_digest if ruleset_digest is not None else _default_ruleset_digest(norm)

    key = CanaryCacheKey(
        tool=norm,
        version=eff_ver,
        binary_sha=eff_sha,
        language_version=eff_lang,
        ruleset_digest=eff_digest,
    )
    if use_cache and key in _CANARY_CACHE:
        return _CANARY_CACHE[key]

    executor = tool_executor or SandboxToolExecutor()
    with tempfile.TemporaryDirectory(prefix=f"{CONST_CANARY_WORKDIR_PREFIX}{norm}-") as tmp_dir:
        workdir = Path(tmp_dir)
        materialize_canary_fixtures(workdir)
        request = build_canary_request(norm, workdir, language_version=language_version)
        run = executor.run(request)

    result = evaluate_canary_gate(norm, _canary_output(norm, run), cache_key=key)
    executor.settle(run, success=result.passed)
    if use_cache:
        _CANARY_CACHE[key] = result
    return result


__all__ = [
    "CONST_CANARY_TOOLS",
    "CanaryCacheKey",
    "CanaryResult",
    "build_canary_request",
    "clear_canary_cache",
    "evaluate_canary_gate",
    "get_canary_cache",
    "materialize_canary_fixtures",
    "normalize_kubernetes_version",
    "parse_canary_output",
    "parse_requires_python_target_version",
    "resolve_mypy_python_version",
    "resolve_review_kubernetes_version",
    "resolve_ruff_target_version",
    "resolve_tool_binary",
    "resolve_tool_version_and_sha",
    "run_tool_canary",
]
