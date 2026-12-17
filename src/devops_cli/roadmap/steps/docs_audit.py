"""The roadmap step `docs-audit`: audit links, lint, style, stale pages, and code docs (#5155).

One run clones the repository, runs the checks on the clone and reconciles the finding issues. A
runner Job runs the same three parts as the phases of its three containers (#3700, #9270):
`prepare` clones into `work/` of the run folder, the agent phase runs the checks, which run code of
the clone, and writes the groups to `out/`, and `publish` reads the groups as data and reconciles
the finding issues. Only `prepare` and `publish` hold the App key, and the agent phase makes no
GitHub request.

A check tool that fails, or whose output does not parse, stops the run with a `ToolExecutionError`
that names the tool and the end of its output on one line (#9519). It never gives a finding or a
clean audit. `devops docs check --format json` writes a versioned JSON defect document to stdout
and exits 0 with no defect or 1 with defects (#9546).
"""

from __future__ import annotations

import fnmatch
import json
import re
import subprocess
import tomllib
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any, Final

import yaml
from pydantic import ConfigDict, TypeAdapter, ValidationError

from devops_cli.config.commands import BIN_GIT, BIN_UV
from devops_cli.config.constants import (
    CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS,
    CONST_GITHUB_CLONE_URL,
    CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE,
    CONST_ROADMAP_DOCS_AUDIT_GROUPS_MAX_BYTES,
    CONST_SOURCE_ROOT_DIR,
)
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import load_settings
from devops_cli.core.binaries import require_binary
from devops_cli.core.process import run_subprocess, token_permissions_scope
from devops_cli.docs.defects import GENERATED_DOC_RULES, DocsCheckDocument
from devops_cli.docs.inventory import hand_written_documents
from devops_cli.dry_run import PlannedRequest
from devops_cli.exceptions import ConfigurationError, GitOperationError
from devops_cli.exceptions.roadmap import PhaseOutputError
from devops_cli.exceptions.tools import ToolExecutionError
from devops_cli.github.app_installation import row_token_permissions
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.github.session import GitHubSession, get_github_session
from devops_cli.project.profile import resolve_profile
from devops_cli.roadmap.finding_issues import (
    FindingCategory,
    FindingEntry,
    FindingIssueGroup,
    FindingIssuesPlan,
    FindingKind,
    dry_run_finding_issues,
    reconcile_finding_issues,
    render_finding_issues_plan,
)
from devops_cli.roadmap.implement.implement_size import runner_size
from devops_cli.roadmap.intake.intake import CandidateOutcome, NewCandidate
from devops_cli.roadmap.job_launcher import RunnerUnit
from devops_cli.roadmap.phases.files import RunFolders, read_output
from devops_cli.roadmap.phases.run_counts import report_run_counts, tallied_run, write_run_counts
from devops_cli.roadmap.steps.docs_audit_claims import collect_claim_groups
from devops_cli.security.sanitizer import mask_secrets

_JOB_NAME: Final[str] = "docs-audit"
_PUSH_INPUT_KEY: Final[str] = "push"
# The folder of the clone in the work folder: a temporary folder for one run, `work/` of the run
# folder on the phases.
_CLONE_DIRNAME: Final[str] = "repo"
# The groups file of the agent phase: a list of finding groups, with no key outside the model.
_GROUPS: Final[TypeAdapter[tuple[FindingIssueGroup, ...]]] = TypeAdapter(
    tuple[FindingIssueGroup, ...], config=ConfigDict(extra="forbid")
)
_LINKS_CHECK: Final[str] = "links"
_LINT_CHECK: Final[str] = "markdown-lint"
_STYLE_CHECK: Final[str] = "style"
_STALE_CHECK: Final[str] = "stale-docs"
_CODE_DOC_CHECK: Final[str] = "code-with-no-doc"
_DRIFT_CHECK: Final[str] = "drift"

_LINK_RULES: Final[frozenset[str]] = frozenset({"MD051", "MD057"})
_DEFAULT_DOC_GLOBS: Final[tuple[str, ...]] = ("docs/**/*.md", "*.md")
DOCS_AUDIT_GLOBS: list[str] = list(_DEFAULT_DOC_GLOBS)
# The rules that rumdl checks in a repository with no Markdown config (#4899). The options, and no
# config file in the parent of the clone, keep each reported path relative to the clone (#9518).
_DEFAULT_RUMDL_ARGS: Final[tuple[str, ...]] = ("--no-config", "--enable", "MD038,MD051,MD057")
# Frozen accepted ADRs, OpenSpec plans, archived agent notes, fixtures, and vendored paths are
# never edited to fix links or Markdown lint rules (#10068).
_DEFAULT_RUMDL_EXCLUDE_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:docs/adr/\d{4}-|openspec/changes/|docs/agent/archive/|tests/fixtures/|node_modules/)"
)
# rumdl and Vale exit 1 when they find defects, and 2 or more when they fail.
_LINT_EXIT_CODES: Final[frozenset[int]] = frozenset({0, 1})
_REPO_MARKDOWN_CONFIGS: Final[tuple[str, ...]] = (
    ".rumdl.toml",
    "rumdl.toml",
    ".markdownlint.json",
    ".markdownlint.jsonc",
    ".markdownlint.yaml",
    ".markdownlint.yml",
    ".markdownlint-cli2.jsonc",
    ".markdownlint-cli2.yaml",
    ".markdownlint-cli2.cjs",
    ".markdownlint-cli2.mjs",
)
_IGNORED_PARAM_NAMES: Final[frozenset[str]] = frozenset(
    {"help", "install_completion", "show_completion"}
)
# The most characters of the output of a failed check tool that its error keeps.
_TOOL_OUTPUT_TAIL_CHARS: Final[int] = 300


@dataclass(frozen=True)
class DocsAuditResult:
    """Output of running or dry-running `docs-audit` for one repository."""

    repo: str
    mode: RowMode
    groups: tuple[FindingIssueGroup, ...] = ()
    plan: FindingIssuesPlan | None = None
    requests: tuple[PlannedRequest, ...] = ()
    write_requests: tuple[PlannedRequest, ...] = ()
    dry_run: bool = False
    result_line: str = ""

    def to_json(self) -> str:
        """Render a single JSON line summarizing groups, planned requests, and result line."""
        payload = {
            "repo": self.repo,
            "mode": self.mode,
            "dry_run": self.dry_run,
            "groups": [
                {
                    "job": g.job,
                    "check": g.check,
                    "key": g.key,
                    "category": g.normalized_category().value,
                    "findings": len(g.findings),
                }
                for g in self.groups
            ],
            "requests": [{"method": r.method, "target": r.target} for r in self.requests],
            "result_line": self.result_line,
        }
        return json.dumps(payload)


def _normalize_repo_path(clone_dir: Path, raw_path: str) -> str:
    candidate = raw_path.strip().rstrip(":.")
    path = Path(candidate)
    if path.is_absolute():
        try:
            return path.resolve().relative_to(clone_dir.resolve()).as_posix()
        except ValueError:
            pass
    cleaned = candidate.removeprefix("./")
    return cleaned or "docs"


def _doc_globs(clone_dir: Path) -> tuple[str, ...]:
    if not (clone_dir / ".devops" / "project.toml").is_file():
        return tuple(DOCS_AUDIT_GLOBS)
    try:
        resolved = resolve_profile(clone_dir)
    except ConfigurationError, OSError:
        return tuple(DOCS_AUDIT_GLOBS)
    layout = getattr(resolved.profile, "layout", None)
    if layout is None:
        return tuple(DOCS_AUDIT_GLOBS)
    docs_globs = tuple(getattr(layout, "docs", ()) or ())
    gen_globs = tuple(getattr(layout, "generated", ()) or ())
    combined = tuple(dict.fromkeys([*docs_globs, *gen_globs]))
    return combined or tuple(DOCS_AUDIT_GLOBS)


def matches_docs_globs(paths: Sequence[str]) -> bool:
    """Return True when any path in `paths` matches the shared `DOCS_AUDIT_GLOBS` (#5159)."""
    globs = tuple(DOCS_AUDIT_GLOBS)
    return any(PurePosixPath(path).full_match(pattern) for path in paths for pattern in globs)


def docs_audit_unit(repo: str) -> RunnerUnit:
    """Return the runner Job unit for a scoped `docs-audit` run of `repo` (#5159, #9523).

    The args hold no `--confirm`, so the push Job writes nothing. Filing a finding needs the
    intake model, and the container `publish` holds no model key (#10418)."""
    ref = RepoRef(repo)
    return RunnerUnit(
        row=ServiceRow.DOCS_AUDIT,
        repo=ref,
        item=0,
        args=("roadmap", "step", "docs-audit", "--repo", repo),
        size=runner_size(ServiceRow.DOCS_AUDIT),
        name=ref.unit_name(ServiceRow.DOCS_AUDIT, _PUSH_INPUT_KEY),
        deadline=7200,
    )


def launch_docs_audit(repo: str, *, jobs: Any = None) -> str:
    """Launch one `devops-cli-runner` Job for `ServiceRow.DOCS_AUDIT`; return its Job name (#5159, #9523)."""
    from devops_cli.exceptions.k8s import ClusterJobExistsError
    from devops_cli.k8s.cluster_job_api import ClusterJobs
    from devops_cli.roadmap.job_launcher import launch

    unit = docs_audit_unit(repo)
    api = jobs or ClusterJobs()
    try:
        return launch(api, unit)
    except ClusterJobExistsError:
        return unit.name


def _collect_markdown_files(clone_dir: Path) -> tuple[str, ...]:
    patterns = _doc_globs(clone_dir)
    found: list[str] = []
    seen: set[str] = set()
    for pattern in patterns:
        for path in sorted(clone_dir.glob(pattern)):
            if not path.is_file() or path.suffix.lower() != ".md":
                continue
            rel = path.relative_to(clone_dir).as_posix()
            if rel.startswith(".git/") or rel in seen:
                continue
            seen.add(rel)
            found.append(rel)
    return tuple(sorted(found))


def _has_repo_markdown_config(clone_dir: Path) -> bool:
    if any((clone_dir / name).is_file() for name in _REPO_MARKDOWN_CONFIGS):
        return True
    pyproject = clone_dir / "pyproject.toml"
    if not pyproject.is_file():
        return False
    text = pyproject.read_text(encoding="utf-8", errors="replace")
    return "[tool.rumdl" in text


def _clone_repo(repo: str, work_dir: Path, recorded: list[PlannedRequest]) -> Path:
    clone_dir = work_dir / _CLONE_DIRNAME
    url = CONST_GITHUB_CLONE_URL.format(repo=repo)
    argv = (BIN_GIT, "clone", "--depth", "1", url, str(clone_dir))
    recorded.append(PlannedRequest(method="git", target=f"clone {repo}", argv=argv))
    proc = run_subprocess(argv, check=False, quiet=True)
    if proc.returncode != 0:
        reason = mask_secrets((proc.stderr or proc.stdout or "").strip())
        raise GitOperationError(f"git clone {repo} failed: {reason}", operation="clone")
    return clone_dir


def _tool_failed(
    tool: str, proc: subprocess.CompletedProcess[str], what: str
) -> ToolExecutionError:
    """The error of a check tool that failed (#9519): the tool, what went wrong, its exit code and
    the end of its output on one line, masked. Vale writes an error as indented JSON, so one line
    of it holds no cause. The full output is masked before the join and the cut: the masker reads
    a keyword and its value on one line, and the cut can remove the text that lets it find a
    secret. The mask of the raw output is the project form of a subprocess error, as in
    `_clone_repo`, and the masker does not take a value on the line after its keyword by design
    (`_build_secret_patterns` of `security/sanitizer.py`), so the join adds no second mask."""
    raw = proc.stderr if (proc.stderr or "").strip() else (proc.stdout or "")
    output = " ".join(mask_secrets(raw).split())
    tail = output[-_TOOL_OUTPUT_TAIL_CHARS:] if output else "no output"
    return ToolExecutionError(
        f"{tool} {what} (exit code {proc.returncode}): {tail}", tool_name=tool
    )


def _tool_json[T](
    tool: str,
    proc: subprocess.CompletedProcess[str],
    shape: type[T],
    *,
    exit_codes: Collection[int] = _LINT_EXIT_CODES,
    text: str | None = None,
) -> T:
    """The JSON output of a check tool, of the type `shape` (#9519): `text`, or else its stdout.
    Another exit code, output that is not JSON, or JSON of another type is an error of the tool."""
    if proc.returncode not in exit_codes:
        raise _tool_failed(tool, proc, "failed")
    try:
        parsed = json.loads(proc.stdout if text is None else text)
    except ValueError as exc:
        raise _tool_failed(tool, proc, "printed no JSON") from exc
    if not isinstance(parsed, shape):
        raise _tool_failed(tool, proc, f"printed JSON that is no {shape.__name__}")
    return parsed


def _rumdl_config_exclude_globs(clone_dir: Path) -> tuple[str, ...]:
    """Read `exclude` globs from `.rumdl.toml`, `rumdl.toml`, or `pyproject.toml` (#10068)."""
    globs: list[str] = []
    for name in (".rumdl.toml", "rumdl.toml"):
        cfg_path = clone_dir / name
        if not cfg_path.is_file():
            continue
        try:
            data = tomllib.loads(cfg_path.read_text(encoding="utf-8", errors="replace"))
        except tomllib.TOMLDecodeError:
            continue
        section = data.get("global") if isinstance(data.get("global"), dict) else data
        raw = section.get("exclude") if isinstance(section, dict) else None
        if isinstance(raw, list):
            globs.extend(str(item) for item in raw if isinstance(item, str) and item.strip())
    pyproject = clone_dir / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8", errors="replace"))
        except tomllib.TOMLDecodeError:
            data = {}
        tool_rumdl = (data.get("tool") or {}).get("rumdl") if isinstance(data, dict) else None
        if isinstance(tool_rumdl, dict):
            section = (
                tool_rumdl.get("global")
                if isinstance(tool_rumdl.get("global"), dict)
                else tool_rumdl
            )
            raw = section.get("exclude") if isinstance(section, dict) else None
            if isinstance(raw, list):
                globs.extend(str(item) for item in raw if isinstance(item, str) and item.strip())
    return tuple(dict.fromkeys(globs))


def _compile_hook_exclude(hook: object) -> re.Pattern[str] | None:
    if not isinstance(hook, dict) or hook.get("id") != "rumdl-check" or hook.get("files"):
        return None
    raw_exclude = hook.get("exclude")
    if not isinstance(raw_exclude, str) or not raw_exclude.strip():
        return None
    try:
        return re.compile(raw_exclude)
    except re.error:
        return None


def _pre_commit_rumdl_exclude_patterns(clone_dir: Path) -> tuple[re.Pattern[str], ...]:
    """Read `exclude` regexes from general `rumdl-check` hooks in `.pre-commit-config.yaml` (#10068)."""
    cfg_path = clone_dir / ".pre-commit-config.yaml"
    if not cfg_path.is_file():
        return ()
    try:
        loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8", errors="replace"))
    except yaml.YAMLError:
        return ()
    if not isinstance(loaded, dict):
        return ()
    hooks = [
        hook
        for repo_entry in (loaded.get("repos") or ())
        if isinstance(repo_entry, dict)
        for hook in (repo_entry.get("hooks") or ())
    ]
    return tuple(pat for hook in hooks if (pat := _compile_hook_exclude(hook)) is not None)


def _is_rumdl_excluded(
    rel_path: str,
    *,
    exclude_globs: tuple[str, ...],
    exclude_regexes: tuple[re.Pattern[str], ...],
) -> bool:
    if _DEFAULT_RUMDL_EXCLUDE_RE.search(rel_path):
        return True
    if any(pattern.search(rel_path) for pattern in exclude_regexes):
        return True
    posix = PurePosixPath(rel_path)
    return any(
        posix.full_match(glob) or fnmatch.fnmatchcase(rel_path, glob) for glob in exclude_globs
    )


def _filter_rumdl_files(clone_dir: Path, markdown_files: tuple[str, ...]) -> tuple[str, ...]:
    exclude_globs = _rumdl_config_exclude_globs(clone_dir)
    exclude_regexes = _pre_commit_rumdl_exclude_patterns(clone_dir)
    return tuple(
        rel
        for rel in markdown_files
        if not _is_rumdl_excluded(rel, exclude_globs=exclude_globs, exclude_regexes=exclude_regexes)
    )


def _run_rumdl(clone_dir: Path, markdown_files: tuple[str, ...]) -> list[dict[str, Any]]:
    filtered = _filter_rumdl_files(clone_dir, markdown_files)
    if not filtered:
        return []
    rumdl_bin = require_binary(
        "rumdl", install_hint="Install rumdl to audit repository Markdown links and lint rules."
    )
    args = [str(rumdl_bin), "check", "--output-format", "json"]
    if not _has_repo_markdown_config(clone_dir):
        args.extend(_DEFAULT_RUMDL_ARGS)
    args.extend(filtered)
    proc = run_subprocess(args, cwd=clone_dir, check=False, quiet=True)
    parsed = _tool_json("rumdl", proc, list)
    return [row for row in parsed if isinstance(row, dict)]


def _groups_from_rumdl(
    repo: str, clone_dir: Path, items: list[dict[str, Any]]
) -> list[FindingIssueGroup]:
    exclude_globs = _rumdl_config_exclude_globs(clone_dir)
    exclude_regexes = _pre_commit_rumdl_exclude_patterns(clone_dir)
    links_by_page: dict[str, list[FindingEntry]] = {}
    lint_by_page: dict[str, list[FindingEntry]] = {}
    for item in items:
        rule = str(item.get("rule") or "rumdl").strip()
        page = _normalize_repo_path(clone_dir, str(item.get("file") or ""))
        if _is_rumdl_excluded(page, exclude_globs=exclude_globs, exclude_regexes=exclude_regexes):
            continue
        line = item.get("line")
        location = f"{page}:{line}" if isinstance(line, int) else page
        entry = FindingEntry(
            location=location,
            rule=rule,
            text=str(item.get("message") or rule).strip(),
        )
        bucket = links_by_page if rule in _LINK_RULES else lint_by_page
        bucket.setdefault(page, []).append(entry)

    groups: list[FindingIssueGroup] = []
    for page in sorted(links_by_page):
        groups.append(
            FindingIssueGroup(
                repo=repo,
                job=_JOB_NAME,
                check=_LINKS_CHECK,
                key=page,
                kind=FindingKind.DOCS,
                category=FindingCategory.LINKS,
                title=f"fix broken links in {page}",
                findings=tuple(links_by_page[page]),
            )
        )
    for page in sorted(lint_by_page):
        groups.append(
            FindingIssueGroup(
                repo=repo,
                job=_JOB_NAME,
                check=_LINT_CHECK,
                key=page,
                kind=FindingKind.DOCS,
                category=FindingCategory.LINT,
                title=f"fix Markdown lint defects in {page}",
                findings=tuple(lint_by_page[page]),
            )
        )
    return groups


def _run_vale_style(repo: str, clone_dir: Path) -> list[FindingIssueGroup]:
    if not (clone_dir / ".vale.ini").is_file():
        return []
    hand_written = tuple(
        path.relative_to(clone_dir).as_posix() for path in hand_written_documents(clone_dir)
    )
    if not hand_written:
        return []
    vale_bin = require_binary(
        "vale", install_hint="Install Vale to audit prose style on hand-written pages."
    )
    proc = run_subprocess(
        [str(vale_bin), "--output=JSON", *hand_written],
        cwd=clone_dir,
        check=False,
        quiet=True,
    )
    parsed = _tool_json("vale", proc, dict)

    groups: list[FindingIssueGroup] = []
    for raw_file in sorted(parsed):
        alerts = parsed[raw_file]
        if not isinstance(alerts, list) or not alerts:
            continue
        page = _normalize_repo_path(clone_dir, str(raw_file))
        findings = tuple(
            FindingEntry(
                location=f"{page}:{alert['Line']}" if isinstance(alert.get("Line"), int) else page,
                rule=str(alert.get("Check") or "vale"),
                text=str(alert.get("Message") or alert.get("Check") or "style defect"),
            )
            for alert in alerts
            if isinstance(alert, dict)
        )
        if findings:
            groups.append(
                FindingIssueGroup(
                    repo=repo,
                    job=_JOB_NAME,
                    check=_STYLE_CHECK,
                    key=page,
                    kind=FindingKind.DOCS,
                    category=FindingCategory.STYLE,
                    title=f"fix prose style defects in {page}",
                    findings=findings,
                )
            )
    return groups


def _check_stale_docs(repo: str, clone_dir: Path) -> list[FindingIssueGroup]:
    proc = run_subprocess(
        [BIN_UV, "run", "devops", "docs", "check", "--format", "json"],
        cwd=clone_dir,
        check=False,
        quiet=True,
    )
    payload = _tool_json("devops docs check", proc, dict)
    try:
        document = DocsCheckDocument.model_validate(payload)
    except ValidationError as exc:
        raise _tool_failed("devops docs check", proc, "printed an invalid defect document") from exc
    by_page: dict[str, list[FindingEntry]] = {}
    for defect in document.defects:
        page = _normalize_repo_path(clone_dir, defect.path)
        location = f"{page}:{defect.line}" if defect.line is not None else page
        by_page.setdefault(page, []).append(
            FindingEntry(location=location, rule=defect.rule, text=defect.message)
        )
    return [
        FindingIssueGroup(
            repo=repo,
            job=_JOB_NAME,
            check=_STALE_CHECK,
            key=page,
            kind=FindingKind.DOCS,
            category=FindingCategory.STALE_DOCS,
            title=(
                f"regenerate stale doc {page}"
                if all(entry.rule in GENERATED_DOC_RULES for entry in by_page[page])
                else f"fix the docs check defects of {page}"
            ),
            findings=tuple(by_page[page]),
        )
        for page in sorted(by_page)
    ]


def _inspect_params(full_path: str, params: Any, buckets: dict[str, list[FindingEntry]]) -> None:
    if not full_path:
        return
    for param in params or ():
        if not isinstance(param, dict) or param.get("hidden"):
            continue
        pname = str(param.get("name") or "").strip()
        if pname in _IGNORED_PARAM_NAMES or str(param.get("description") or "").strip():
            continue
        buckets.setdefault(full_path, []).append(
            FindingEntry(
                location=f"{full_path} --{pname}",
                rule="empty-param-description",
                text=f"Parameter `{pname}` of `{full_path}` has an empty description.",
            )
        )


def _inspect_command(cmd: dict[str, Any], buckets: dict[str, list[FindingEntry]]) -> None:
    if cmd.get("hidden"):
        return
    full_path = str(cmd.get("full_path") or cmd.get("name") or "").strip()
    if full_path:
        if not str(cmd.get("summary") or "").strip():
            buckets.setdefault(full_path, []).append(
                FindingEntry(
                    location=full_path,
                    rule="empty-summary",
                    text=f"Command `{full_path}` has an empty help summary.",
                )
            )
        if not str(cmd.get("description") or "").strip():
            buckets.setdefault(full_path, []).append(
                FindingEntry(
                    location=full_path,
                    rule="empty-description",
                    text=f"Command `{full_path}` has an empty description.",
                )
            )
    _inspect_params(full_path, cmd.get("params"), buckets)
    for sub in cmd.get("subcommands") or ():
        if isinstance(sub, dict):
            _inspect_command(sub, buckets)


def _inspect_named_entries(
    rows: Any,
    *,
    name_keys: tuple[str, ...],
    rule: str,
    buckets: dict[str, list[FindingEntry]],
) -> None:
    if not isinstance(rows, list):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        label = next((str(row.get(k) or "").strip() for k in name_keys if row.get(k)), "")
        if not label:
            continue
        summary = str(row.get("summary") or "").strip() if "summary" in row else None
        desc = str(row.get("description") or "").strip() if "description" in row else None
        if summary == "" or desc == "":
            buckets.setdefault(label, []).append(
                FindingEntry(
                    location=label,
                    rule=rule,
                    text=f"Entry `{label}` has an empty summary or description.",
                )
            )


def _check_code_with_no_doc(repo: str, clone_dir: Path, work_dir: Path) -> list[FindingIssueGroup]:
    schema_dir = work_dir / "docs-schema"
    schema_dir.mkdir(parents=True, exist_ok=True)
    proc = run_subprocess(
        [
            BIN_UV,
            "run",
            "devops",
            "docs",
            "generate",
            "--format",
            "json",
            "--output-dir",
            str(schema_dir),
        ],
        cwd=clone_dir,
        check=False,
        quiet=True,
    )
    schema_file = schema_dir / "cli_schema.json"
    schema = schema_file.read_text(encoding="utf-8") if schema_file.is_file() else None
    payload = _tool_json("devops docs generate", proc, dict, exit_codes=(0,), text=schema)

    buckets: dict[str, list[FindingEntry]] = {}
    for group in payload.get("groups") or ():
        if not isinstance(group, dict):
            continue
        for cmd in group.get("commands") or ():
            if isinstance(cmd, dict):
                _inspect_command(cmd, buckets)
    _inspect_named_entries(
        payload.get("env_vars"),
        name_keys=("env_var", "name"),
        rule="empty-env-description",
        buckets=buckets,
    )
    _inspect_named_entries(
        payload.get("mcp_tools"),
        name_keys=("name",),
        rule="empty-tool-description",
        buckets=buckets,
    )
    for section in ("settings", "errors", "metrics"):
        _inspect_named_entries(
            payload.get(section),
            name_keys=("name", "key", "option_key", "code"),
            rule=f"empty-{section}-description",
            buckets=buckets,
        )

    return [
        FindingIssueGroup(
            repo=repo,
            job=_JOB_NAME,
            check=_CODE_DOC_CHECK,
            key=symbol,
            kind=FindingKind.FEAT,
            category=FindingCategory.MISSING_FUNCTIONALITY,
            area="docs",
            title=f"add documentation for {symbol}",
            findings=tuple(buckets[symbol]),
        )
        for symbol in sorted(buckets)
    ]


def _check_drift(repo: str, clone_dir: Path) -> list[FindingIssueGroup]:
    probe = run_subprocess(
        [BIN_UV, "run", "devops", "docs", "drift", "--help"],
        cwd=clone_dir,
        check=False,
        quiet=True,
    )
    probe_text = f"{probe.stdout or ''}\n{probe.stderr or ''}".lower()
    if "no such command" in probe_text:
        return []
    if probe.returncode != 0:
        raise _tool_failed("devops docs drift --help", probe, "failed")

    proc = run_subprocess(
        [BIN_UV, "run", "devops", "docs", "drift", "--format", "json"],
        cwd=clone_dir,
        check=False,
        quiet=True,
    )
    payload = _tool_json("devops docs drift", proc, dict)
    raw_findings = payload.get("findings", payload.get("items", []))
    if not isinstance(raw_findings, list):
        raise _tool_failed("devops docs drift", proc, "printed findings that are no list")

    by_page: dict[str, list[FindingEntry]] = {}
    for item in raw_findings:
        if not isinstance(item, dict):
            continue
        page = _normalize_repo_path(clone_dir, str(item.get("page") or item.get("file") or ""))
        by_page.setdefault(page, []).append(
            FindingEntry(
                location=page,
                rule=str(item.get("rule") or "drift"),
                text=str(item.get("message") or item.get("text") or "documentation drift"),
            )
        )
    return [
        FindingIssueGroup(
            repo=repo,
            job=_JOB_NAME,
            check=_DRIFT_CHECK,
            key=page,
            kind=FindingKind.DOCS,
            category=FindingCategory.STALE_DOCS,
            title=f"fix documentation drift in {page}",
            findings=tuple(by_page[page]),
        )
        for page in sorted(by_page)
    ]


def _collect_groups(
    repo: str,
    clone_dir: Path,
    work_dir: Path,
    *,
    now: datetime | None = None,
) -> list[FindingIssueGroup]:
    groups: list[FindingIssueGroup] = []
    markdown_files = _collect_markdown_files(clone_dir)
    if markdown_files:
        groups.extend(_groups_from_rumdl(repo, clone_dir, _run_rumdl(clone_dir, markdown_files)))
    groups.extend(_run_vale_style(repo, clone_dir))
    holds_cli = (clone_dir / CONST_SOURCE_ROOT_DIR / "devops_cli").is_dir()
    claim_kwargs: dict[str, Any] = {}
    if holds_cli:
        claim_kwargs["check_commands"] = False
    if now is not None:
        claim_kwargs["now"] = now
    groups.extend(collect_claim_groups(repo, clone_dir, markdown_files, **claim_kwargs))
    if holds_cli:
        groups.extend(_check_stale_docs(repo, clone_dir))
        groups.extend(_check_code_with_no_doc(repo, clone_dir, work_dir))
        groups.extend(_check_drift(repo, clone_dir))
    return groups


def dry_run_docs_audit(repo: str, *, mode: RowMode | None = None) -> DocsAuditResult:
    """Return planned `docs-audit` requests without cloning, tooling, or network I/O (#5155)."""
    active_mode: RowMode = mode or load_settings().roadmap.docs_audit.mode
    if active_mode == "off":
        return DocsAuditResult(
            repo=repo,
            mode=active_mode,
            dry_run=True,
            result_line=f"docs-audit skipped for {repo} (mode=off)",
        )
    finding_plan = dry_run_finding_issues(repo, job=_JOB_NAME)
    clone_url = CONST_GITHUB_CLONE_URL.format(repo=repo)
    reads: tuple[PlannedRequest, ...] = (
        PlannedRequest(
            method="git",
            target=f"clone {repo}",
            argv=(BIN_GIT, "clone", "--depth", "1", clone_url, "<tmp-clone>"),
        ),
        *finding_plan.requests,
    )
    return DocsAuditResult(
        repo=repo,
        mode=active_mode,
        plan=finding_plan,
        requests=reads,
        write_requests=finding_plan.writes,
        dry_run=True,
        result_line=f"docs-audit dry-run for {repo}: {len(reads)} planned read(s)",
    )


def _active_mode(mode: RowMode | None) -> RowMode:
    return mode or load_settings().roadmap.docs_audit.mode


def _skipped(repo: str) -> DocsAuditResult:
    return DocsAuditResult(
        repo=repo, mode="off", result_line=f"docs-audit skipped for {repo} (mode=off)"
    )


def _reconcile(
    repo: str,
    groups: Sequence[FindingIssueGroup],
    *,
    mode: RowMode,
    confirm: bool,
    session: GitHubSession | None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None,
    now: datetime | None,
    recorded: Sequence[PlannedRequest] = (),
) -> DocsAuditResult:
    """Reconcile the finding issues of `groups`; write only in mode `on` with `confirm`."""
    gh_session = session or get_github_session()
    finding_plan = reconcile_finding_issues(
        groups,
        repo=repo,
        job=_JOB_NAME,
        filer=filer,
        client=gh_session.client,
        confirm=mode == "on" and confirm,
        now=now,
        dry_run=False,
    )
    summary = render_finding_issues_plan(finding_plan)
    return DocsAuditResult(
        repo=repo,
        mode=mode,
        groups=tuple(groups),
        plan=finding_plan,
        requests=tuple(recorded) + finding_plan.requests,
        write_requests=finding_plan.writes,
        dry_run=False,
        result_line=f"docs-audit ({mode}) for {repo}: {len(groups)} group(s)\n{summary}",
    )


def _audit_docs_audit(
    repo: str,
    *,
    active_mode: RowMode,
    confirm: bool,
    clone_dir: Path | None,
    session: GitHubSession | None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None,
    now: datetime | None,
) -> DocsAuditResult:
    recorded: list[PlannedRequest] = []
    with TemporaryDirectory(prefix="devops-docs-audit-") as tmp:
        work_dir = Path(tmp)
        target_clone = clone_dir if clone_dir is not None else _clone_repo(repo, work_dir, recorded)
        groups = _collect_groups(repo, target_clone, work_dir, now=now)

    return _reconcile(
        repo,
        groups,
        mode=active_mode,
        confirm=confirm,
        session=session,
        filer=filer,
        now=now,
        recorded=recorded,
    )


def run_docs_audit(
    repo: str,
    *,
    mode: RowMode | None = None,
    confirm: bool = False,
    dry_run: bool = False,
    clone_dir: Path | None = None,
    session: GitHubSession | None = None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None = None,
    now: datetime | None = None,
) -> DocsAuditResult:
    """Audit repository documentation links, lint, style, stale pages, and gaps (#5155)."""
    active_mode = _active_mode(mode)
    if active_mode == "off":
        return _skipped(repo)
    if dry_run:
        return dry_run_docs_audit(repo, mode=active_mode)

    with token_permissions_scope(row_token_permissions(ServiceRow.DOCS_AUDIT)):
        return _audit_docs_audit(
            repo,
            active_mode=active_mode,
            confirm=confirm,
            clone_dir=clone_dir,
            session=session,
            filer=filer,
            now=now,
        )


def prepare_docs_audit(repo: str, folders: RunFolders, *, mode: RowMode | None = None) -> None:
    """The phase `prepare` (#9270): make the run folder and clone `repo` into its `work/`. It runs
    no code of the clone. In mode `off` it clones nothing."""
    if _active_mode(mode) == "off":
        return
    with token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS):
        _clone_repo(repo, folders.make().work, [])


def collect_docs_audit(
    repo: str,
    folders: RunFolders,
    *,
    mode: RowMode | None = None,
    now: datetime | None = None,
) -> None:
    """The agent phase (#9270): run the checks on the clone that `prepare` made, and write the
    finding groups and the counts of the run (#4589) to `out/`. The checks run code of the clone, so the phase makes no GitHub
    request. In mode `off` it runs no check."""
    if _active_mode(mode) == "off":
        return
    with tallied_run() as tally:
        groups = _collect_groups(repo, folders.work / _CLONE_DIRNAME, folders.work, now=now)
    out = folders.make_out()
    path = out / CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE
    path.write_bytes(_GROUPS.dump_json(tuple(groups)))
    path.chmod(0o600)
    write_run_counts(out, tally.counts(stop_reason="done"))


def _read_groups(repo: str, folders: RunFolders) -> tuple[FindingIssueGroup, ...]:
    """The groups of the agent phase, read as data: each must be a group of the model, of `repo`,
    of this step and of a known kind and category. The message names the file, never its text."""
    name = CONST_ROADMAP_DOCS_AUDIT_GROUPS_FILE
    data = read_output(folders, name, limit=CONST_ROADMAP_DOCS_AUDIT_GROUPS_MAX_BYTES)
    try:
        groups = _GROUPS.validate_json(data)
        for group in groups:
            group.normalized_kind()
            group.normalized_category()
    except ValueError as exc:
        raise PhaseOutputError(f"The output `{name}` is not of its model") from exc
    if any(group.repo != repo or group.job != _JOB_NAME for group in groups):
        raise PhaseOutputError(f"The output `{name}` holds a group of another repository or job")
    return groups


def publish_docs_audit(
    repo: str,
    folders: RunFolders,
    *,
    mode: RowMode | None = None,
    confirm: bool = False,
    session: GitHubSession | None = None,
    filer: Callable[[NewCandidate], CandidateOutcome | int | None] | None = None,
    now: datetime | None = None,
) -> DocsAuditResult:
    """The phase `publish` (#9270): read the groups of the agent phase as data and reconcile the
    finding issues, as one run does. It runs no code of the clone. In mode `off` it reads nothing
    and gives the skip."""
    active_mode = _active_mode(mode)
    if active_mode == "off":
        return _skipped(repo)
    report_run_counts(folders)
    with token_permissions_scope(row_token_permissions(ServiceRow.DOCS_AUDIT)):
        groups = _read_groups(repo, folders)
        return _reconcile(
            repo,
            groups,
            mode=active_mode,
            confirm=confirm,
            session=session,
            filer=filer,
            now=now,
        )


__all__ = [
    "DOCS_AUDIT_GLOBS",
    "DocsAuditResult",
    "collect_docs_audit",
    "docs_audit_unit",
    "dry_run_docs_audit",
    "launch_docs_audit",
    "matches_docs_globs",
    "prepare_docs_audit",
    "publish_docs_audit",
    "run_docs_audit",
]
