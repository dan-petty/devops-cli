"""GitHub declarative Labels schema loading, diffing, synchronization, and PR taxonomy auditing."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

import yaml
from pydantic import BaseModel, Field, field_validator

from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.config.defaults import DEFAULT_GH_REST_PER_PAGE
from devops_cli.core.passthrough import gh_output_flags
from devops_cli.exceptions.git import GitHubOperationError
from devops_cli.exceptions.validation import ValidationError

if TYPE_CHECKING:
    from devops_cli.dry_run.requests import PlannedRequest


class LabelSpec(BaseModel):
    """Declarative specification for a repository label."""

    name: str
    color: str
    description: str = ""

    @field_validator("color")
    @classmethod
    def normalize_color(cls, v: str) -> str:
        """Strip optional leading hash and uppercase hex string."""
        clean = v.strip().lstrip("#").upper()
        if not clean:
            raise ValueError("Label color cannot be empty")
        return clean


class LabelSyncResult(BaseModel):
    """Outcome summary of a declarative label synchronization operation."""

    created_count: int = 0
    updated_count: int = 0
    deleted_count: int = 0
    unchanged_count: int = 0
    before_count: int = 0
    after_count: int = 0
    dry_run: bool = False
    created: list[str] = Field(default_factory=list)
    updated: list[str] = Field(default_factory=list)
    deleted: list[str] = Field(default_factory=list)


class LabelAuditResult(BaseModel):
    """Audit finding for a Pull Request missing required taxonomy labels."""

    pr_number: int
    issue: str
    title: str = ""
    labels: list[str] = Field(default_factory=list)


def load_label_file(path: Path = Path(".github/labels.yml")) -> tuple[list[LabelSpec], list[str]]:
    """Load desired label specs and removed label names from a declarative YAML file."""
    if not path.is_file():
        raise GitHubOperationError(
            f"Label specs file not found: {path}",
            operation="load_label_specs",
            details={"path": str(path)},
        )

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise GitHubOperationError(
            f"Failed to parse label specs YAML {path}: {exc}",
            operation="load_label_specs",
            details={"path": str(path), "error": str(exc)},
        ) from exc

    if isinstance(raw, dict):
        labels_raw = raw.get("labels", [])
        removed_raw = raw.get("removed", [])
        if not isinstance(labels_raw, list) or not isinstance(removed_raw, list):
            raise GitHubOperationError(
                f"Expected 'labels' and 'removed' lists in {path}",
                operation="load_label_specs",
                details={"path": str(path)},
            )
        if not all(isinstance(name, str) for name in removed_raw):
            raise GitHubOperationError(
                f"Expected string label names in 'removed' in {path}",
                operation="load_label_specs",
                details={"path": str(path)},
            )
        return [LabelSpec(**item) for item in labels_raw if isinstance(item, dict)], list(
            removed_raw
        )

    if not isinstance(raw, list):
        raise GitHubOperationError(
            f"Expected list of label specifications in {path}, got {type(raw).__name__}",
            operation="load_label_specs",
            details={"path": str(path)},
        )

    return [LabelSpec(**item) for item in raw if isinstance(item, dict)], []


def load_label_specs(path: Path = Path(".github/labels.yml")) -> list[LabelSpec]:
    """Load and validate declarative label specifications from YAML."""
    specs, _ = load_label_file(path)
    return specs


def load_issue_form_labels(template_dir: Path = Path(".github/ISSUE_TEMPLATE")) -> set[str]:
    """Collect label names automatically applied by GitHub issue forms in `template_dir`."""
    if not template_dir.is_dir():
        return set()
    names: set[str] = set()
    for path in sorted(template_dir.iterdir()):
        if path.suffix not in (".yml", ".yaml") or not path.is_file():
            continue
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("labels"), list):
            names.update(str(item) for item in raw["labels"])
    return names


def validate_removed_labels(
    removed: Sequence[str],
    desired: Sequence[LabelSpec] | Collection[str],
    issue_form_labels: Collection[str],
) -> None:
    """Refuse removed labels that are still desired or written by an issue form."""
    desired_names = {item.name if isinstance(item, LabelSpec) else item for item in desired}
    conflicts = sorted(set(removed) & (desired_names | set(issue_form_labels)))
    if conflicts:
        raise ValidationError(
            f"Removed labels cannot be desired or written by issue forms: {', '.join(conflicts)}",
            field="removed",
        )


def _normalize_color_val(color: str | None) -> str:
    """Normalize hex color string for case-insensitive comparison."""
    return (color or "").strip().lstrip("#").upper()


def _is_label_equal(spec: LabelSpec, existing: dict[str, Any]) -> bool:
    """Check if existing remote label definition matches the desired spec."""
    remote_color = _normalize_color_val(existing.get("color"))
    remote_desc = (existing.get("description") or "").strip()
    return spec.color == remote_color and spec.description.strip() == remote_desc


def diff_labels(
    desired: list[LabelSpec], existing: list[dict[str, Any]]
) -> tuple[list[LabelSpec], list[LabelSpec], list[LabelSpec]]:
    """Partition desired label specs into (to_create, to_update, unchanged)."""
    existing_map = {item.get("name", ""): item for item in existing if isinstance(item, dict)}

    to_create: list[LabelSpec] = []
    to_update: list[LabelSpec] = []
    unchanged: list[LabelSpec] = []

    for spec in desired:
        if spec.name not in existing_map:
            to_create.append(spec)
        elif not _is_label_equal(spec, existing_map[spec.name]):
            to_update.append(spec)
        else:
            unchanged.append(spec)

    return to_create, to_update, unchanged


class LabelClient(Protocol):
    """The label calls sync makes; `GhCliClient` provides them."""

    def get_labels(self, repo: str) -> list[dict[str, Any]]: ...

    def create_label(self, repo: str, name: str, color: str, description: str = "") -> object: ...

    def edit_label(self, repo: str, name: str, color: str, description: str = "") -> object: ...

    def delete_label(self, repo: str, name: str) -> object: ...


def sync_repository_labels(
    client: LabelClient,
    repo: str,
    desired: list[LabelSpec],
    dry_run: bool = False,
    *,
    removed: Sequence[str] = (),
    issue_form_labels: Collection[str] | None = None,
) -> LabelSyncResult:
    """Synchronize remote repository labels with desired declarative specifications.

    A failed client call propagates as raised, so a sync that stopped part way is never
    reported as done.
    """
    validate_removed_labels(
        removed, desired, issue_form_labels if issue_form_labels is not None else ()
    )
    existing = client.get_labels(repo)
    existing_names = {item.get("name", "") for item in existing if isinstance(item, dict)}
    to_create, to_update, unchanged = diff_labels(desired, existing)
    to_delete = [name for name in removed if name in existing_names]
    before_count = len(existing)
    after_count = before_count + len(to_create) - len(to_delete)

    result = LabelSyncResult(
        created_count=len(to_create),
        updated_count=len(to_update),
        deleted_count=len(to_delete),
        unchanged_count=len(unchanged),
        before_count=before_count,
        after_count=after_count,
        dry_run=dry_run,
        created=[s.name for s in to_create],
        updated=[s.name for s in to_update],
        deleted=to_delete,
    )

    if dry_run:
        return result

    for spec in to_create:
        client.create_label(repo, spec.name, spec.color, spec.description)

    for spec in to_update:
        client.edit_label(repo, spec.name, spec.color, spec.description)

    for name in to_delete:
        client.delete_label(repo, name)

    return result


def sync_labels_requests(
    repo: str, desired: list[LabelSpec], *, removed: Sequence[str] = ()
) -> list[PlannedRequest]:
    """Planned requests for synchronizing repository labels."""
    from devops_cli.config.defaults import DEFAULT_GH_LABEL_LIST_LIMIT
    from devops_cli.roadmap.request_plan import planned_gh

    list_args = [
        "label",
        "list",
        "--json",
        "name,color,description",
        "--limit",
        str(DEFAULT_GH_LABEL_LIST_LIMIT),
        "--repo",
        repo,
    ]
    requests = [planned_gh(list_args, f"repos/{repo}/labels")]
    for spec in desired:
        color = spec.color.lstrip("#")
        create_args = [
            "label",
            "create",
            spec.name,
            "--color",
            color,
            "--description",
            spec.description,
            "--repo",
            repo,
        ]
        requests.append(
            planned_gh(
                create_args,
                f"repos/{repo}/labels/{spec.name}",
                condition=f"label {spec.name} missing or changed",
            )
        )
    for name in removed:
        delete_args = ["label", "delete", name, "--yes", "--repo", repo]
        requests.append(
            planned_gh(
                delete_args,
                f"repos/{repo}/labels/{name}",
                condition=f"label {name} exists on repository",
            )
        )
    return requests


def _check_pr_labels(pr: dict[str, Any]) -> LabelAuditResult | None:
    """Evaluate a single PR for compliance with required taxonomy labels."""
    label_entries = pr.get("labels", [])
    names: list[str] = [
        lbl.get("name", "") if isinstance(lbl, dict) else getattr(lbl, "name", str(lbl))
        for lbl in label_entries
    ]

    has_type = any(n.startswith("type/") for n in names)
    has_scope = any(n.startswith("scope/") for n in names)

    if has_type and has_scope:
        return None

    issue_desc: str
    if not has_type and not has_scope:
        issue_desc = "Missing both type and scope labels (e.g. type/feature, scope/ai)"
    elif not has_type:
        issue_desc = "Missing type label (e.g. type/feature, type/bug, type/chore)"
    else:
        issue_desc = "Missing scope label (e.g. scope/ai, scope/k8s, scope/cli)"

    return LabelAuditResult(
        pr_number=pr.get("number", 0),
        title=pr.get("title", ""),
        issue=issue_desc,
        labels=names,
    )


def audit_repository_labels(prs: list[dict[str, Any]]) -> list[LabelAuditResult]:
    """Audit pull requests for presence of mandatory type/ and scope/ taxonomy labels."""
    findings: list[LabelAuditResult] = []
    for pr in prs:
        finding = _check_pr_labels(pr)
        if finding:
            findings.append(finding)
    return findings


def label_list_args(
    *,
    repo: str | None = None,
    search: str | None = None,
    sort: str | None = None,
    order: str | None = None,
    limit: int = DEFAULT_GH_REST_PER_PAGE,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """Build CLI arguments for `gh label list` pass-through."""
    cmd = [CONST_GH_CLI, "label", "list", "--limit", str(limit)]
    if search:
        cmd.extend(["--search", search])
    if sort:
        cmd.extend(["--sort", sort])
    if order:
        cmd.extend(["--order", order])
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    if repo:
        cmd.extend(["--repo", repo])
    return cmd


def plan_label_list(
    *,
    repo: str | None = None,
    search: str | None = None,
    sort: str | None = None,
    order: str | None = None,
    limit: int = DEFAULT_GH_REST_PER_PAGE,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[PlannedRequest]:
    """Planned request for `devops gh label list`."""
    from devops_cli.roadmap.request_plan import planned_gh

    target = repo or ":owner/:repo"
    args = label_list_args(
        repo=repo,
        search=search,
        sort=sort,
        order=order,
        limit=limit,
        json_fields=json_fields,
        jq_expr=jq_expr,
        template=template,
    )
    return [planned_gh(args[1:], f"repos/{target}/labels")]
