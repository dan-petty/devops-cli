"""GitHub Projects v2: the board template and its views.

No roadmap job reads or writes a board: labels hold an Item's fields (ADR 0042), and the
built-in GitHub Projects workflows keep cards synchronized (#5291).
"""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field

from devops_cli.config.constants import (
    CONST_GH_CLI,
    CONST_GH_PROJECT_SCOPE,
    CONST_PROJECT_TEMPLATE_PATH,
)
from devops_cli.config.defaults import (
    DEFAULT_GH_MAX_PAGINATED_PAGES,
    DEFAULT_GH_PROJECT_ITEM_PAGE_POINTS,
    DEFAULT_GH_PROJECT_OPTION_COLOR,
    DEFAULT_GH_REST_PER_PAGE,
)
from devops_cli.core.repo import find_repo_root
from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions.git import (
    GitHubNotFoundError,
    GitHubOperationError,
    GitHubScopeError,
    GitHubUnreadError,
)
from devops_cli.github.error_classifier import (
    classify_gh_failure,
    gh_http_status,
    is_gh_owner_lookup_failure,
    unlisted_entry,
)
from devops_cli.github.owner_lookup import owner_lookup_failure
from devops_cli.github.project_read import (
    BoardBudgetPayload,
    BoardItemsPage,
    FieldListingPayload,
    GraphQLBudget,
    board_budget_args,
    board_items_args,
    field_list_args,
    read_cost,
    require_budget,
    require_floor,
)
from devops_cli.github.rate_limiter import run_gh
from devops_cli.github.session import get_github_session
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.stores.store import ItemField

logger = logging.getLogger(__name__)


def _parse_json_stdout(raw_stdout: str) -> Any:
    """Parse JSON stdout directly with `json.loads`, returning `None` when invalid."""
    if not raw_stdout:
        return None
    try:
        return json.loads(raw_stdout)
    except json.JSONDecodeError:
        return None


class ProjectFieldOption(BaseModel):
    """Option for single-select project custom fields."""

    name: str
    color: str = DEFAULT_GH_PROJECT_OPTION_COLOR
    description: str = ""


class ProjectField(BaseModel):
    """Custom field definition in a GitHub Projects v2 template."""

    name: str
    type: str
    description: str = ""
    options: list[ProjectFieldOption] = Field(default_factory=list)


class ProjectView(BaseModel):
    """Standardized view definition for GitHub Projects v2."""

    name: str
    layout: str
    group_by: str | None = None
    visible_fields: list[str] = Field(default_factory=list)
    filter: str | None = None
    sort_by: list[dict[str, str]] = Field(default_factory=list)
    date_fields: list[str] = Field(default_factory=list)
    description: str = ""


class ProjectTemplate(BaseModel):
    """GitHub Projects v2 workspace template with fields and views."""

    model_config = ConfigDict(extra="ignore")

    name: str
    description: str = ""
    short_name: str = ""
    fields: list[ProjectField] = Field(default_factory=list)
    views: list[ProjectView] = Field(default_factory=list)


def project_template_path(template_path: Path | None = None) -> Path:
    """The template file given, or `.github/project-template.json` at the root of the checkout
    the command runs in, from any of its subdirectories (#1010)."""
    return template_path or find_repo_root() / CONST_PROJECT_TEMPLATE_PATH


def load_project_template(template_path: Path | None = None) -> ProjectTemplate:
    """Load and validate declarative GitHub Projects v2 template from JSON."""
    path = project_template_path(template_path)
    if not path.is_file():
        raise GitHubOperationError(
            f"Project template file not found: {path}",
            operation="load_project_template",
            details={"path": str(path)},
        )

    try:
        content = path.read_text(encoding="utf-8")
        return ProjectTemplate.model_validate_json(content)
    except Exception as exc:
        raise GitHubOperationError(
            f"Failed to load project template {path}: {exc}",
            operation="load_project_template",
            details={"path": str(path), "error": str(exc)},
        ) from exc


def _gh_output(proc: subprocess.CompletedProcess[str]) -> str:
    """What a failed gh command reported: gh writes a failure to stderr. Its stdout holds
    GitHub's answer, possibly partial data with item titles, and is never classified."""
    return (proc.stderr or "").strip()


def verify_project_auth_scopes() -> None:
    """Verify that gh can list projects: a rate limit or no accepted login raises the class the
    gh classifier names, a missing scope asks for the `project` scope board sync needs, and any
    other failure is left to the command that follows."""
    proc = run_gh(
        [CONST_GH_CLI, "project", "list", "--owner", "@me", "--format", "json"],
        check=False,
    )
    if proc.returncode == 0:
        return
    refused = classify_gh_failure(
        _gh_output(proc), exit_code=proc.returncode, operation="verify_project_auth_scopes"
    )
    if isinstance(refused, GitHubScopeError):
        raise GitHubScopeError(
            f"The GitHub token lacks the `{CONST_GH_PROJECT_SCOPE}` scope that board sync needs "
            f"({refused.details['output']}); run `gh auth refresh -s {CONST_GH_PROJECT_SCOPE}`, "
            "which includes read:project",
            operation="verify_project_auth_scopes",
            details=refused.details,
        ) from refused
    if refused is not None:
        raise refused


def _find_project_in_list(projects: list[Any], target: str) -> dict[str, Any] | None:
    """Find a project by matching lowercased title."""
    clean_target = target.strip().lower()
    for p in projects:
        if isinstance(p, dict) and str(p.get("title", "")).strip().lower() == clean_target:
            return cast(dict[str, Any], p)
    return None


# The argument builders below are what the reads run and what `reconcile_dry_run` lists, so the
# request plan cannot drift from the run.
_USER_LOGIN_ARGS: tuple[str, ...] = ("api", "user", "--jq", ".login")
_OWNER_BOARD_ENDPOINTS: tuple[str, ...] = ("users/{owner}/projectsV2", "orgs/{owner}/projectsV2")
_REPOSITORY_BOARDS_QUERY = (
    "query($owner: String!, $repo: String!) { "
    "repository(owner: $owner, name: $repo) { "
    "projectsV2(first: 20) { nodes { number title id url } } } }"
)


def _owner_boards_args(endpoint: str, owner: str) -> list[str]:
    """The REST read of `owner`'s boards from one of `_OWNER_BOARD_ENDPOINTS`."""
    return ["api", endpoint.format(owner=owner), "-H", "Accept: application/vnd.github+json"]


def _project_list_args(owner_arg: str) -> list[str]:
    """`gh project list` of `owner_arg`'s boards."""
    return ["project", "list", "--owner", owner_arg, "--format", "json"]


def _repository_boards_args(owner: str, repo: str) -> list[str]:
    """The GraphQL read of the boards linked to `repo`."""
    clean_repo = repo.split("/")[-1] if "/" in repo else repo
    clean_owner = owner.split("/")[0] if "/" in owner else owner
    return [
        "api",
        "graphql",
        "-f",
        f"query={_REPOSITORY_BOARDS_QUERY}",
        "-F",
        f"owner={clean_owner}",
        "-F",
        f"repo={clean_repo}",
    ]


_CURRENT_USER_CACHE: str | None = None
_PROJECT_OWNER_ARG_CACHE: dict[str, str] = {}


def reset_project_caches() -> None:
    """Clear the cached authenticated GitHub user and project owner arguments."""
    global _CURRENT_USER_CACHE
    _CURRENT_USER_CACHE = None
    _PROJECT_OWNER_ARG_CACHE.clear()


def get_authenticated_user() -> str | None:
    """Retrieve the username of the currently authenticated GitHub CLI user."""
    global _CURRENT_USER_CACHE
    if _CURRENT_USER_CACHE is not None:
        return _CURRENT_USER_CACHE
    proc = run_gh([CONST_GH_CLI, *_USER_LOGIN_ARGS], check=False, quiet=True)
    if proc.returncode == 0 and proc.stdout.strip():
        _CURRENT_USER_CACHE = proc.stdout.strip().lower()
        return _CURRENT_USER_CACHE
    return None


def _project_login(owner: str) -> str:
    """The login a board read names its owner by; `@me` is the signed-in user's."""
    login = owner.strip()
    return (get_authenticated_user() or login) if login == "@me" else login


def _gh_command(args: list[str]) -> subprocess.CompletedProcess[str]:
    """One gh command of a board read, through `run_gh`."""
    return run_gh([CONST_GH_CLI, *args], check=False, quiet=True)


def read_failure(proc: subprocess.CompletedProcess[str], what: str, operation: str) -> Exception:
    """The error a read of `what` that exited non-zero raises: the class the gh classifier
    names from gh's stderr, else a failed read of `what` quoting stderr, or stdout when gh wrote
    nothing to stderr. A board read's `--owner <login>` has no `@me` fallback, so an owner
    lookup gh dropped the cause of is decided by GraphQL's own budget (#983)."""
    err_output = _gh_output(proc)
    said = err_output or (proc.stdout or "").strip()
    classified = classify_gh_failure(err_output, exit_code=proc.returncode, operation=operation)
    if classified is not None and is_gh_owner_lookup_failure(err_output):
        return owner_lookup_failure(
            classified, read=_gh_command, failed=f"Failed to read {what}", operation=operation
        )
    return classified or GitHubOperationError(
        f"Failed to read {what} (exit {proc.returncode}): {said[:256]}",
        operation=operation,
        details={"read": what},
    )


def _read_lookup_failure(
    proc: subprocess.CompletedProcess[str], what: str, operation: str
) -> Exception:
    """The error a lookup read of `what` that exited non-zero raises: the class the gh
    classifier names from gh's stderr, else GitHubNotFoundError on 404, or GitHubUnreadError."""
    err_output = _gh_output(proc)
    said = err_output or (proc.stdout or "").strip()
    classified = classify_gh_failure(err_output, exit_code=proc.returncode, operation=operation)
    if classified is not None:
        return classified
    if gh_http_status(err_output) == 404:
        return GitHubNotFoundError(
            f"GitHub has no {what} (HTTP 404)",
            operation=operation,
            details={"read": what, "exit_code": proc.returncode, "status": 404},
        )
    return GitHubUnreadError(
        f"Failed to read {what} (exit {proc.returncode}): {said[:256]}",
        operation=operation,
        details={"read": what, "exit_code": proc.returncode},
    )


def find_project_via_rest(owner: str, name_or_short: str) -> dict[str, Any] | None:
    """Attempt to locate a remote project via GitHub REST API."""
    for endpoint in _OWNER_BOARD_ENDPOINTS:
        proc = run_gh([CONST_GH_CLI, *_owner_boards_args(endpoint, owner)], check=False, quiet=True)
        if proc.returncode != 0:
            err_output = _gh_output(proc)
            if gh_http_status(err_output) == 404:
                continue
            raise _read_lookup_failure(
                proc, what=f"projects for {owner}", operation="find_remote_project"
            )
        if not proc.stdout.strip():
            raise GitHubUnreadError(
                f"GitHub returned empty projects list for {owner}",
                operation="find_remote_project",
                details={"owner": owner},
            )
        data = _parse_json_stdout(proc.stdout)
        if isinstance(data, list):
            match = _find_project_in_list(data, name_or_short)
            if match:
                return match
        elif isinstance(data, dict) and isinstance(data.get("projects"), list):
            match = _find_project_in_list(data["projects"], name_or_short)
            if match:
                return match
        else:
            raise GitHubUnreadError(
                f"GitHub returned malformed projects response for {owner}",
                operation="find_remote_project",
                details={"owner": owner},
            )
    return None


def resolve_project_owner_arg(owner: str) -> str:
    """Normalize owner argument for gh project CLI commands without hardcoding usernames."""
    clean_owner = owner.strip()
    if clean_owner == "@me":
        return "@me"
    if clean_owner in _PROJECT_OWNER_ARG_CACHE:
        return _PROJECT_OWNER_ARG_CACHE[clean_owner]
    current_user = get_authenticated_user()
    if current_user and clean_owner.lower() == current_user:
        return "@me"
    return clean_owner


def _run_project_cli(
    cmd: list[str], owner_arg: str, check: bool = False, quiet: bool = True
) -> subprocess.CompletedProcess[str]:
    """Execute a gh project CLI command with automated @me fallback on unknown owner type."""
    proc = run_gh(cmd, check=check, quiet=quiet)
    if proc.returncode == 0 or owner_arg == "@me":
        return proc
    if is_gh_owner_lookup_failure(_gh_output(proc)) and "--owner" in cmd:
        fallback_cmd = list(cmd)
        owner_idx = fallback_cmd.index("--owner") + 1
        if owner_idx < len(fallback_cmd):
            fallback_cmd[owner_idx] = "@me"
            fallback_proc = run_gh(fallback_cmd, check=check, quiet=quiet)
            if fallback_proc.returncode == 0:
                _PROJECT_OWNER_ARG_CACHE[owner_arg] = "@me"
            return fallback_proc
    return proc


def find_project_via_cli(owner: str, name_or_short: str) -> dict[str, Any] | None:
    """Fallback to searching projects via gh project list CLI."""
    owner_arg = resolve_project_owner_arg(owner)
    proc = _run_project_cli([CONST_GH_CLI, *_project_list_args(owner_arg)], owner_arg=owner_arg)
    if proc.returncode != 0:
        raise _read_lookup_failure(proc, what=f"{owner} projects", operation="find_remote_project")
    if not proc.stdout.strip():
        raise GitHubUnreadError(
            f"GitHub returned empty projects list for {owner}",
            operation="find_remote_project",
            details={"owner": owner},
        )
    data = _parse_json_stdout(proc.stdout)
    if not isinstance(data, (dict, list)):
        raise GitHubUnreadError(
            f"GitHub returned malformed projects response for {owner}",
            operation="find_remote_project",
            details={"owner": owner},
        )
    projects = (
        data.get("projects", [])
        if isinstance(data, dict)
        else (data if isinstance(data, list) else [])
    )
    if not isinstance(projects, list):
        raise GitHubUnreadError(
            f"GitHub returned malformed projects response for {owner}",
            operation="find_remote_project",
            details={"owner": owner},
        )
    return _find_project_in_list(projects, name_or_short)


def find_project_via_repo(owner: str, repo: str, name_or_short: str) -> dict[str, Any] | None:
    """Locate an existing remote project linked to the target repository."""
    proc = run_gh([CONST_GH_CLI, *_repository_boards_args(owner, repo)], check=False, quiet=True)
    if proc.returncode != 0:
        err_output = _gh_output(proc)
        if gh_http_status(err_output) == 404:
            return None
        raise _read_lookup_failure(
            proc, what=f"projects linked to {owner}/{repo}", operation="find_remote_project"
        )
    if not proc.stdout.strip():
        raise GitHubUnreadError(
            f"GitHub returned empty response for projects linked to {owner}/{repo}",
            operation="find_remote_project",
            details={"owner": owner, "repo": repo},
        )
    data = _parse_json_stdout(proc.stdout)
    if not isinstance(data, dict):
        raise GitHubUnreadError(
            f"GitHub returned malformed response for projects linked to {owner}/{repo}",
            operation="find_remote_project",
            details={"owner": owner, "repo": repo},
        )
    repo_data = data.get("data", {}).get("repository")
    if repo_data is None:
        if data.get("errors"):
            raise _read_lookup_failure(
                proc, what=f"projects linked to {owner}/{repo}", operation="find_remote_project"
            )
        return None
    nodes = repo_data.get("projectsV2", {}).get("nodes", [])
    if not isinstance(nodes, list):
        raise GitHubUnreadError(
            f"GitHub returned malformed nodes for projects linked to {owner}/{repo}",
            operation="find_remote_project",
            details={"owner": owner, "repo": repo},
        )
    return _find_project_in_list(nodes, name_or_short)


def find_remote_project(
    owner: str, name_or_short: str, repo: str | None = None
) -> dict[str, Any] | None:
    """Locate an existing remote project by title or short name, checking linked repository first."""
    if repo:
        matched = find_project_via_repo(owner, repo, name_or_short)
        if matched:
            return matched
    return find_project_via_rest(owner, name_or_short) or find_project_via_cli(owner, name_or_short)


def find_project_by_template(owner: str, repo: str, template: ProjectTemplate) -> int | None:
    """The number of `owner`'s board named as `template` names it, by title, then short name."""
    for name in _template_names(template):
        matched = find_remote_project(owner, name, repo=repo)
        if matched and matched.get("number"):
            return int(matched["number"])
    return None


def _template_names(template: ProjectTemplate) -> list[str]:
    """The names a board made from `template` goes by: its title, then its short name."""
    return [template.name, *([template.short_name] if template.short_name else [])]


def create_remote_project(owner: str, title: str) -> dict[str, Any]:
    """Create a new remote GitHub Projects v2 board."""
    current_user = get_authenticated_user()
    if current_user and "github-actions" in current_user:
        raise GitHubOperationError(
            f"GitHub Actions runner ('{current_user}') does not have permission to create user-owned Projects v2 "
            f"boards for '{owner}'. Please link the project to the repository or configure repository secret "
            "'PROJECT_TOKEN' with a Personal Access Token having 'project' and 'repo' scopes.",
            operation="create_remote_project",
            details={"owner": owner, "title": title},
        )
    owner_arg = resolve_project_owner_arg(owner)
    proc = _run_project_cli(
        [
            CONST_GH_CLI,
            "project",
            "create",
            "--owner",
            owner_arg,
            "--title",
            title,
            "--format",
            "json",
        ],
        owner_arg=owner_arg,
    )
    if proc.returncode != 0:
        refused = classify_gh_failure(
            _gh_output(proc), exit_code=proc.returncode, operation="create_remote_project"
        )
        if refused is not None:
            raise refused
        said = _gh_output(proc) or (proc.stdout or "").strip()
        raise GitHubOperationError(
            f"Failed to create GitHub Projects v2 board '{title}': {said}",
            operation="create_remote_project",
            details={"owner": owner, "title": title},
        )
    parsed = _parse_json_stdout(proc.stdout)
    return cast(dict[str, Any], parsed) if isinstance(parsed, dict) else {"title": title}


def link_project_args(project_number: int, owner: str, repo: str) -> list[str]:
    """Arguments for linking a project to a repository."""
    return [
        "project",
        "link",
        str(project_number),
        "--owner",
        owner,
        "--repo",
        repo,
    ]


def link_project_requests(project_number: int, owner: str, repo: str) -> list[PlannedRequest]:
    """Planned requests for linking a project to a repository."""
    from devops_cli.roadmap.request_plan import planned_gh

    requests: list[PlannedRequest] = []
    clean_owner = owner.strip()
    if clean_owner == "@me":
        requests.append(
            planned_gh(list(_USER_LOGIN_ARGS), MESSAGES.project.request_targets["login"])
        )
        clean_owner = MESSAGES.project.request_placeholders["login"]
    clean_repo_name = repo.split("/")[-1] if "/" in repo else repo
    full_repo = f"{clean_owner}/{clean_repo_name}"
    cmd = link_project_args(project_number, clean_owner, full_repo)
    requests.append(planned_gh(cmd, f"link project #{project_number} to {full_repo}"))
    return requests


def link_project_to_repository(project_number: int, owner: str, repo: str) -> bool:
    """Link a GitHub Projects v2 board to a target repository."""
    clean_owner = owner.strip()
    if clean_owner == "@me":
        current_user = get_authenticated_user()
        clean_owner = current_user or "@me"
    clean_repo_name = repo.split("/")[-1] if "/" in repo else repo
    full_repo = f"{clean_owner}/{clean_repo_name}"
    proc = run_gh(
        [
            CONST_GH_CLI,
            *link_project_args(project_number, clean_owner, full_repo),
        ],
        check=False,
        quiet=True,
    )
    if proc.returncode != 0:
        refused = classify_gh_failure(
            _gh_output(proc), exit_code=proc.returncode, operation="link_project_to_repository"
        )
        if refused is not None:
            raise refused
        said = _gh_output(proc) or (proc.stdout or "").strip()
        raise GitHubOperationError(
            f"Failed to link project #{project_number} to {full_repo} (exit {proc.returncode}): {said[:256]}",
            operation="link_project_to_repository",
            details={
                "project_number": project_number,
                "repo": full_repo,
                "exit_code": proc.returncode,
            },
        )
    return True


def project_workflows_args(project_id: str) -> list[str]:
    """Arguments for querying raw ProjectV2 workflow nodes via GraphQL."""
    query = (
        "query($id: ID!) { "
        "node(id: $id) { "
        "... on ProjectV2 { "
        "workflows(first: 20) { "
        "nodes { id name number enabled } } } } }"
    )
    return [
        "api",
        "graphql",
        "-f",
        f"query={query}",
        "-F",
        f"id={project_id}",
    ]


def project_workflows_requests(
    project_number: int, owner: str, repo: str | None = None
) -> list[PlannedRequest]:
    """Planned requests for retrieving built-in project workflows."""
    from devops_cli.roadmap.request_plan import planned_gh

    requests: list[PlannedRequest] = []
    clean_owner = owner.strip()
    if clean_owner == "@me":
        requests.append(
            planned_gh(list(_USER_LOGIN_ARGS), MESSAGES.project.request_targets["login"])
        )
        clean_owner = MESSAGES.project.request_placeholders["login"]
    if repo:
        clean_repo_name = repo.split("/")[-1] if "/" in repo else repo
        requests.append(
            planned_gh(
                _repository_boards_args(clean_owner, clean_repo_name),
                f"boards linked to {clean_owner}/{clean_repo_name}",
            )
        )
    requests.extend(
        [
            planned_gh(
                _owner_boards_args(endpoint, clean_owner),
                f"{clean_owner}'s boards",
            )
            for endpoint in _OWNER_BOARD_ENDPOINTS
        ]
    )
    proj_id = f"<project_{project_number}_id>"
    requests.append(
        planned_gh(
            project_workflows_args(proj_id),
            f"workflows of project #{project_number}",
        )
    )
    return requests


def fetch_project_workflow_nodes(proj_id: str) -> list[dict[str, Any]]:
    """Query raw ProjectV2 workflow nodes via GraphQL."""
    cmd = [CONST_GH_CLI, *project_workflows_args(proj_id)]
    proc = run_gh(cmd, check=False, quiet=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    data = _parse_json_stdout(proc.stdout)
    if not isinstance(data, dict):
        return []
    nodes = data.get("data", {}).get("node", {}).get("workflows", {}).get("nodes", [])
    return [w for w in nodes if isinstance(w, dict)] if isinstance(nodes, list) else []


def get_project_workflows(
    project_number: int,
    owner: str,
    repo: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve built-in ProjectV2 workflows and automation states."""
    proj = find_remote_project(owner, str(project_number), repo=repo)
    if not proj:
        proj_list = list_remote_projects(owner)
        proj = next((p for p in proj_list if p.get("number") == project_number), None)
    if not proj:
        return []
    proj_id = proj.get("id") or proj.get("node_id")
    if not proj_id:
        return []

    nodes = fetch_project_workflow_nodes(str(proj_id))
    clean_owner = owner.split("/")[0] if "/" in owner else owner
    base_url = f"https://github.com/users/{clean_owner}/projects/{project_number}/workflows"
    return [
        {
            "id": w.get("id", ""),
            "name": w.get("name", ""),
            "number": w.get("number", 0),
            "enabled": bool(w.get("enabled", False)),
            "url": f"{base_url}/{w.get('number')}" if w.get("number") else base_url,
        }
        for w in nodes
    ]


def field_create_args(owner_arg: str, project_number: int | str, field: ProjectField) -> list[str]:
    """Arguments for creating a custom field in a GitHub Projects v2 board."""
    cmd = [
        "project",
        "field-create",
        str(project_number),
        "--owner",
        owner_arg,
        "--name",
        field.name,
    ]
    if field.type == "single_select" and field.options:
        opts = ",".join(opt.name for opt in field.options)
        cmd.extend(["--data-type", "SINGLE_SELECT", "--single-select-options", opts])
    else:
        cmd.extend(["--data-type", "TEXT"])
    return cmd


def provision_single_field(owner: str, project_number: int, field: ProjectField) -> bool:
    """Provision a single custom field in a GitHub Projects v2 board."""
    owner_arg = resolve_project_owner_arg(owner)
    cmd = field_create_args(owner_arg, project_number, field)
    proc = _run_project_cli(cmd, owner_arg=owner_arg)
    if proc.returncode != 0:
        refused = classify_gh_failure(
            _gh_output(proc), exit_code=proc.returncode, operation="provision_remote_project_fields"
        )
        if refused is not None:
            raise refused
        said = _gh_output(proc) or (proc.stdout or "").strip()
        raise GitHubOperationError(
            f"Failed to create field '{field.name}' on project #{project_number} (exit {proc.returncode}): {said[:256]}",
            operation="provision_remote_project_fields",
            details={
                "project_number": project_number,
                "field": field.name,
                "exit_code": proc.returncode,
            },
        )
    return True


def fetch_existing_fields_by_name(owner: str, project_number: int) -> dict[str, Any]:
    """Retrieve existing fields indexed by lowercase name through fail-closed FieldListingPayload."""

    login = _project_login(owner)
    what = f"project #{project_number} fields"
    listing = gh_read(
        field_list_args(login, project_number), FieldListingPayload, what, "fetch_project_fields"
    )
    _require_whole(
        project_number, len(listing.fields), listing.total_count, what, "fetch_project_fields"
    )
    return {field.name.lower(): field for field in listing.fields}


def provision_remote_project_fields(
    project_number: int, owner: str, fields: list[ProjectField]
) -> list[str]:
    """Create the template fields the board lacks, and never edit an existing field's options.

    GitHub replaces a single-select field's whole option list, and its option input takes no
    id, so every option it is sent gets a new id and every card loses its value. No command
    edits an existing board's options: a person edits them in the board's field settings,
    which keep ids.
    """
    owner_arg = resolve_project_owner_arg(owner)
    existing_fields_by_name = fetch_existing_fields_by_name(owner, project_number)
    missing = [field for field in fields if field.name.lower() not in existing_fields_by_name]
    return [
        field.name for field in missing if provision_single_field(owner_arg, project_number, field)
    ]


def _extract_item_url(it: dict[str, Any]) -> str | None:
    """Extract canonical URL from a project item representation."""
    content = it.get("content") or {}
    return content.get("url") or content.get("html_url") or it.get("url") or it.get("html_url")


def _normalize_field_value(raw: Any) -> str | None:
    """Normalize raw field value to string or None."""
    if raw is None:
        return None
    if isinstance(raw, dict):
        return str(raw.get("name") or raw.get("title") or "")
    return str(raw)


def extract_item_fields(it: dict[str, Any]) -> dict[str, str | None]:
    """Extract custom field mapping from project item, handling case variance."""
    fields_by_lower = {str(k).lower(): _normalize_field_value(v) for k, v in it.items()}
    return {
        "status": fields_by_lower.get("status"),
        "priority": fields_by_lower.get("priority"),
        "value": fields_by_lower.get("value"),
        "effort": fields_by_lower.get("effort"),
        "id": fields_by_lower.get("id"),
    }


def gh_read[Payload: BaseModel](
    args: list[str], model: type[Payload], what: str, operation: str = "fetch_project_items"
) -> Payload:
    """One read through `run_gh`, which charges a GraphQL reply the points its `rateLimit`
    reports; raises when GitHub can't be read or answers malformed."""
    proc = _gh_command(args)
    if proc.returncode != 0:
        raise read_failure(proc, what, operation)
    if not proc.stdout or not proc.stdout.strip():
        raise GitHubUnreadError(
            f"GitHub returned empty {what}.",
            operation=operation,
            details={"read": what},
        )
    try:
        return model.model_validate_json(proc.stdout)
    except ValueError as exc:
        raise GitHubOperationError(
            f"GitHub returned malformed {what}: {str(exc)[:256]}",
            operation=operation,
            details={"read": what},
        ) from exc


def read_board(login: str, project_number: int) -> dict[str, dict[str, str | None]]:
    """Every card on the board not archived, by its issue or pull request URL, with its fields.

    The read starts with the roadmap store's budget query (#1125), whose reply reports GraphQL's
    own count of the points left: a read that would leave fewer than the floor refuses there,
    having spent nothing on pages. When the ledger holds no GraphQL entry, or one past its
    reset, `run_gh` refreshes it before sending the query, so an unknown quota is read rather
    than taken as spent. The board is then read a page at a time, each page charging the points
    it cost, and the read stops before a page while fewer than the floor are left. Raises when
    the board cannot be read whole, so a failed read never looks like an empty board.
    """
    what = f"project #{project_number} items"
    probe = gh_read(
        board_budget_args(login, project_number, ""),
        BoardBudgetPayload,
        MESSAGES.project.budget_read.format(what=what),
    )
    require_budget(
        probe.rate_limit,
        read_cost(probe.items.total_count, DEFAULT_GH_PROJECT_ITEM_PAGE_POINTS),
        what,
    )
    listing: dict[str, dict[str, Any]] = {}
    total = probe.items.total_count
    after: str | None = None
    budget: GraphQLBudget = probe.rate_limit
    for page in range(1, DEFAULT_GH_MAX_PAGINATED_PAGES + 1):
        if page > 1:
            require_floor(budget, what, page)
        read = gh_read(
            board_items_args(login, project_number, "", after=after), BoardItemsPage, what
        )
        budget = read.rate_limit
        total = read.items.total_count
        listing.update((entry["id"], entry) for entry in read.listed())
        after = read.next_cursor()
        if after is None:
            break
    _require_whole(
        project_number,
        len(listing),
        total,
        what,
        "fetch_project_items",
        incomplete=after is not None,
    )
    return {
        url: extract_item_fields(entry)
        for entry in listing.values()
        if (url := _extract_item_url(entry))
    }


def _require_whole(
    project_number: int,
    received: int,
    total: int,
    what: str,
    operation: str,
    *,
    incomplete: bool = False,
) -> None:
    """Raise when a read of `what` got fewer than its `total`, or stopped with a page left, so
    a partial read never looks whole."""
    if incomplete or received < total:
        raise GitHubOperationError(
            f"Read {received} of {total} {what}, so the read is incomplete.",
            operation=operation,
            details={"project_number": project_number, "received": received, "total": total},
        )


def read_field_options(login: str, project_number: int) -> dict[str, tuple[str, ...]]:
    """The board's own fields' options by field name, which are the values a write can set.

    Raises when the fields can't be read whole or the board has no Status options, so an unread
    field never lets every unset card default to New over its `status/*` label.
    """

    what = f"project #{project_number} fields"
    listing = gh_read(
        field_list_args(login, project_number), FieldListingPayload, what, "fetch_project_fields"
    )
    _require_whole(
        project_number, len(listing.fields), listing.total_count, what, "fetch_project_fields"
    )
    options = listing.options()
    if not options.get(ItemField.STATUS):
        raise GitHubOperationError(
            MESSAGES.project.no_status_options.format(number=project_number),
            operation="fetch_project_fields",
            details={"project_number": project_number},
        )
    return options


def _repository_list_path(repo: str, kind: str, state: str) -> str:
    """The REST listing of `repo`'s issues or pull requests in `state`, a full page at a time."""
    return f"/repos/{repo}/{kind}?state={state}&per_page={DEFAULT_GH_REST_PER_PAGE}"


def _fetch_repository_list(repo: str, kind: str, state: str) -> list[dict[str, Any]]:
    """Read every linked page of a repository's issues or pull requests through the GitHub
    session, raising when a page can't be read or holds no list, or an entry is not an object:
    the read fails rather than return a shorter list."""
    path = _repository_list_path(repo, kind, state)
    items = list(get_github_session().paginate(path))
    for item in items:
        if not isinstance(item, dict):
            raise unlisted_entry(item, path=path)
    return items


def fetch_repository_issues(repo: str, state: str = "open") -> list[dict[str, Any]]:
    """Retrieve candidate issues from the repository via GitHub API.

    The issues endpoint also returns pull requests without their merge state; pull requests are
    read separately from the pulls endpoint.
    """
    return [it for it in _fetch_repository_list(repo, "issues", state) if "pull_request" not in it]


def fetch_repository_prs(repo: str, state: str = "open") -> list[dict[str, Any]]:
    """Retrieve candidate PRs from the repository via GitHub API."""
    return _fetch_repository_list(repo, "pulls", state)


def map_view_layout(layout: str) -> str:
    """Map template layout string to GraphQL ProjectV2ViewLayout enum."""
    cleaned = layout.strip().lower()
    if "board" in cleaned:
        return "BOARD_LAYOUT"
    if "roadmap" in cleaned:
        return "ROADMAP_LAYOUT"
    return "TABLE_LAYOUT"


def remote_project_views_args(owner: str, repo: str) -> list[str]:
    """Arguments for querying remote ProjectV2 views via GraphQL."""
    repo_clean = repo.split("/")[-1]
    query = (
        f"query {{ repository(owner: {json.dumps(owner)}, name: {json.dumps(repo_clean)}) {{ "
        f"projectsV2(first: 5) {{ nodes {{ id number title views(first: 20) {{ nodes {{ id name layout }} }} }} }} }} }}"
    )
    return ["api", "graphql", "-f", f"query={query}"]


def audit_project_requests(
    owner: str, repo: str, template: ProjectTemplate
) -> list[PlannedRequest]:
    """Planned requests for auditing project board drift."""
    from devops_cli.roadmap.request_plan import planned_gh

    cmd = remote_project_views_args(owner, repo)
    return [planned_gh(cmd, f"projects and views linked to {owner}/{repo}")]


def audit_views_requests(owner: str, repo: str, template: ProjectTemplate) -> list[PlannedRequest]:
    """Planned requests for auditing remote project views."""
    return audit_project_requests(owner, repo, template)


def create_project_view_args(project_id: str, name: str, layout: str) -> list[str]:
    """Arguments for creating a project view via GraphQL mutation."""
    layout_enum = map_view_layout(layout)
    mutation = (
        f"mutation {{ createProjectV2View(input: {{ projectId: {json.dumps(project_id)}, "
        f"name: {json.dumps(name)}, layout: {layout_enum} }}) {{ projectV2View {{ id name }} }} }}"
    )
    return ["api", "graphql", "-f", f"query={mutation}"]


def rename_default_view_args(view_id: str, name: str, layout: str) -> list[str]:
    """Arguments for renaming default View 1 via GraphQL mutation."""
    layout_enum = map_view_layout(layout)
    mutation = (
        f"mutation {{ updateProjectV2View(input: {{ viewId: {json.dumps(view_id)}, "
        f"name: {json.dumps(name)}, layout: {layout_enum} }}) {{ projectV2View {{ id name }} }} }}"
    )
    return ["api", "graphql", "-f", f"query={mutation}"]


def sync_views_requests(owner: str, repo: str, template: ProjectTemplate) -> list[PlannedRequest]:
    """Planned requests for synchronizing standardized views with remote project."""
    from devops_cli.roadmap.request_plan import planned_gh

    requests: list[PlannedRequest] = [
        planned_gh(
            ["project", "list", "--owner", "@me", "--format", "json"],
            "verify project scope",
        ),
        planned_gh(
            remote_project_views_args(owner, repo),
            f"projects and views linked to {owner}/{repo}",
        ),
    ]
    for view in template.views:
        requests.append(
            planned_gh(
                create_project_view_args("<project_id>", view.name, view.layout),
                f"create view '{view.name}'",
            )
        )
    return requests


def get_remote_project_views(
    owner: str, repo: str
) -> tuple[str | None, int | None, list[dict[str, str]]]:
    """Fetch remote ProjectV2 ID, number, and views for the given repository."""
    cmd = remote_project_views_args(owner, repo)
    proc = run_gh(cmd, check=False, quiet=True)
    if proc.returncode != 0 or not proc.stdout:
        return None, None, []
    data = _parse_json_stdout(proc.stdout)
    if not isinstance(data, dict):
        return None, None, []
    nodes = data.get("data", {}).get("repository", {}).get("projectsV2", {}).get("nodes", [])
    if not nodes:
        return None, None, []
    proj = nodes[0]
    views: list[dict[str, str]] = proj.get("views", {}).get("nodes", [])
    return proj.get("id"), proj.get("number"), views


def create_project_view(project_id: str, name: str, layout: str) -> bool:
    """Create a project view via GraphQL mutation."""
    cmd = create_project_view_args(project_id, name, layout)
    proc = run_gh(
        cmd,
        check=False,
        quiet=True,
    )
    return proc.returncode == 0


def rename_default_view(view_id: str, name: str, layout: str) -> bool:
    """Rename default View 1 via GraphQL mutation."""
    cmd = rename_default_view_args(view_id, name, layout)
    proc = run_gh(
        cmd,
        check=False,
        quiet=True,
    )
    return proc.returncode == 0


def sync_remote_project_views(owner: str, repo: str, template: ProjectTemplate) -> dict[str, Any]:
    """Reconcile template views against the remote GitHub Projects v2 board."""
    verify_project_auth_scopes()
    proj_id, proj_num, existing_views = get_remote_project_views(owner, repo)
    if not proj_id:
        return {
            "project_number": None,
            "created": [],
            "existing": [],
            "status": "No linked project found on repository",
        }

    existing_by_name = {v.get("name", "").lower(): v for v in existing_views}
    created: list[str] = []
    existing: list[str] = []

    for tv in template.views:
        if tv.name.lower() in existing_by_name:
            existing.append(tv.name)
            continue

        if "view 1" in existing_by_name and not created and not existing:
            view1_id = existing_by_name["view 1"].get("id", "")
            if rename_default_view(view1_id, tv.name, tv.layout):
                created.append(tv.name)
                del existing_by_name["view 1"]
                continue

        if create_project_view(proj_id, tv.name, tv.layout):
            created.append(tv.name)

    return {
        "project_number": proj_num,
        "created": created,
        "existing": existing,
        "views": [v.name for v in template.views],
    }


def list_projects_via_rest(owner: str) -> list[dict[str, Any]]:
    """List projects using GitHub REST API."""
    for endpoint in (f"users/{owner}/projectsV2", f"orgs/{owner}/projectsV2"):
        cmd = [CONST_GH_CLI, "api", endpoint, "-H", "Accept: application/vnd.github+json"]
        proc = run_gh(cmd, check=False, quiet=True)
        if proc.returncode != 0:
            err_output = _gh_output(proc)
            if gh_http_status(err_output) == 404:
                continue
            raise _read_lookup_failure(
                proc, what=f"projects for {owner}", operation="list_remote_projects"
            )
        if not proc.stdout.strip():
            continue
        data = _parse_json_stdout(proc.stdout)
        if isinstance(data, list) and data:
            return [
                {
                    "number": p.get("number", 0),
                    "title": p.get("title", ""),
                    "state": p.get("state", "open"),
                    "id": p.get("node_id") or str(p.get("id", "")),
                    "url": p.get("html_url")
                    or f"https://github.com/users/{owner}/projects/{p.get('number', '')}",
                }
                for p in data
                if isinstance(p, dict)
            ]
    return []


def _format_project_list_entry(p: dict[str, Any]) -> dict[str, Any]:
    """Format single project dictionary for list_remote_projects output."""
    return {
        "number": p.get("number", 0),
        "title": p.get("title", ""),
        "state": "closed" if p.get("closed", False) else "open",
        "id": p.get("id", ""),
        "url": p.get("url", ""),
    }


def list_projects_via_cli(owner: str) -> list[dict[str, Any]]:
    """List projects using gh project list CLI command."""
    owner_arg = resolve_project_owner_arg(owner)
    cmd = [CONST_GH_CLI, "project", "list", "--owner", owner_arg, "--format", "json"]
    proc = _run_project_cli(cmd, owner_arg=owner_arg)
    if proc.returncode != 0:
        raise _read_lookup_failure(proc, what=f"{owner} projects", operation="list_remote_projects")
    if not proc.stdout.strip():
        raise GitHubUnreadError(
            f"GitHub returned empty projects list for {owner}",
            operation="list_remote_projects",
            details={"owner": owner},
        )
    data = _parse_json_stdout(proc.stdout)
    if not isinstance(data, (dict, list)):
        raise GitHubUnreadError(
            f"GitHub returned malformed projects response for {owner}",
            operation="list_remote_projects",
            details={"owner": owner},
        )
    raw = (
        data.get("projects", [])
        if isinstance(data, dict)
        else (data if isinstance(data, list) else [])
    )
    if not isinstance(raw, list):
        raise GitHubUnreadError(
            f"GitHub returned malformed projects response for {owner}",
            operation="list_remote_projects",
            details={"owner": owner},
        )
    return [_format_project_list_entry(p) for p in raw if isinstance(p, dict)]


def project_list_requests(owner: str) -> list[PlannedRequest]:
    """Planned requests for listing remote projects."""
    from devops_cli.roadmap.request_plan import planned_gh

    texts = MESSAGES.project
    targets = texts.request_targets
    owner_arg = texts.request_placeholders["owner_arg"].format(owner=owner)
    requests: list[PlannedRequest] = []
    if owner.strip() == "@me":
        requests.append(planned_gh(list(_USER_LOGIN_ARGS), targets["login"]))
    requests.extend(
        [
            planned_gh(
                _owner_boards_args(endpoint, owner),
                targets["owner_boards"].format(owner=owner, found=""),
            )
            for endpoint in _OWNER_BOARD_ENDPOINTS
        ]
    )
    requests.append(
        planned_gh(
            _project_list_args(owner_arg),
            targets["project_list"].format(owner=owner, found=""),
            repeat=texts.request_repeat_owner_fallback,
        )
    )
    return requests


def list_remote_projects(owner: str) -> list[dict[str, Any]]:
    """List GitHub Projects v2 boards belonging to the user or organization."""
    return list_projects_via_rest(owner) or list_projects_via_cli(owner)


def audit_remote_project_views(owner: str, repo: str, template: ProjectTemplate) -> dict[str, Any]:
    """Audit remote project views against template requirements."""
    _, proj_num, existing_views = get_remote_project_views(owner, repo)
    if not proj_num:
        return {
            "project_number": None,
            "compliant": False,
            "missing_views": [v.name for v in template.views],
            "matching_views": [],
            "total_remote_views": 0,
        }

    existing_names = {v.get("name", "").strip().lower() for v in existing_views}
    expected_names = [v.name for v in template.views]
    missing = [name for name in expected_names if name.lower() not in existing_names]
    matching = [name for name in expected_names if name.lower() in existing_names]

    return {
        "project_number": proj_num,
        "compliant": len(missing) == 0,
        "missing_views": missing,
        "matching_views": matching,
        "total_remote_views": len(existing_views),
    }


def audit_project_drift(owner: str, repo: str, template: ProjectTemplate) -> dict[str, Any]:
    """Audit project board health, field presence, and view alignment."""
    views_audit = audit_remote_project_views(owner, repo, template)
    matched = find_remote_project(owner, template.name, repo=repo)
    if not matched and template.short_name:
        matched = find_remote_project(owner, template.short_name, repo=repo)

    proj_num = matched.get("number") if matched else views_audit.get("project_number")
    return {
        "project_number": proj_num,
        "project_found": proj_num is not None,
        "views_compliant": views_audit.get("compliant", False),
        "missing_views": views_audit.get("missing_views", []),
        "matching_views": views_audit.get("matching_views", []),
    }
