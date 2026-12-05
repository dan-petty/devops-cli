"""Argument and dry-run plan builders for `gh repo`, `gh ruleset`, `gh variable`, and `gh org` (#5323)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from devops_cli.config.constants import CONST_GH_CLI
from devops_cli.core.passthrough import gh_output_flags

if TYPE_CHECKING:
    from devops_cli.dry_run.requests import PlannedRequest


def _append_str_flags(cmd: list[str], pairs: Iterable[tuple[str, str | None]]) -> None:
    for flag, value in pairs:
        if value is not None:
            cmd.extend([flag, value])


def _append_bool_flags(cmd: list[str], pairs: Iterable[tuple[str, bool]]) -> None:
    for flag, enabled in pairs:
        if enabled:
            cmd.append(flag)


def _append_tri_bool_flags(cmd: list[str], pairs: Iterable[tuple[str, bool | None]]) -> None:
    for flag, value in pairs:
        if value is True:
            cmd.append(flag)
        elif value is False:
            cmd.append(f"{flag}=false")


def _append_repeated_flags(cmd: list[str], flag: str, values: Sequence[str] | None) -> None:
    for item in values or ():
        cmd.extend([flag, item])


def plan_gh_command(argv: list[str], target: str) -> list[PlannedRequest]:
    """Build a single-item `PlannedRequest` list from a `gh ...` argv and endpoint target."""
    from devops_cli.roadmap.request_plan import planned_gh

    return [planned_gh(argv[1:], target)]


def repo_view_args(
    repository: str | None = None,
    *,
    branch: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh repo view` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "view"]
    if repository:
        cmd.append(repository)
    _append_str_flags(cmd, (("--branch", branch),))
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def repo_list_args(
    owner: str | None = None,
    *,
    archived: bool = False,
    no_archived: bool = False,
    fork: bool = False,
    source: bool = False,
    language: str | None = None,
    limit: int | None = None,
    topic: Sequence[str] | None = None,
    visibility: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh repo list` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "list"]
    if owner:
        cmd.append(owner)
    _append_bool_flags(
        cmd,
        (
            ("--archived", archived),
            ("--no-archived", no_archived),
            ("--fork", fork),
            ("--source", source),
        ),
    )
    _append_str_flags(
        cmd,
        (
            ("--language", language),
            ("--limit", str(limit) if limit is not None else None),
            ("--visibility", visibility),
        ),
    )
    _append_repeated_flags(cmd, "--topic", topic)
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def repo_edit_args(
    repository: str | None = None,
    *,
    description: str | None = None,
    homepage: str | None = None,
    default_branch: str | None = None,
    visibility: str | None = None,
    accept_visibility_change_consequences: bool = False,
    add_topic: Sequence[str] | None = None,
    remove_topic: Sequence[str] | None = None,
    allow_forking: bool | None = None,
    allow_update_branch: bool | None = None,
    delete_branch_on_merge: bool | None = None,
    enable_advanced_security: bool | None = None,
    enable_auto_merge: bool | None = None,
    enable_discussions: bool | None = None,
    enable_issues: bool | None = None,
    enable_merge_commit: bool | None = None,
    enable_projects: bool | None = None,
    enable_rebase_merge: bool | None = None,
    enable_secret_scanning: bool | None = None,
    enable_secret_scanning_push_protection: bool | None = None,
    enable_squash_merge: bool | None = None,
    enable_wiki: bool | None = None,
    squash_merge_commit_message: str | None = None,
    template: bool | None = None,
) -> list[str]:
    """CLI arguments for `gh repo edit` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "edit"]
    if repository:
        cmd.append(repository)
    _append_str_flags(
        cmd,
        (
            ("--description", description),
            ("--homepage", homepage),
            ("--default-branch", default_branch),
            ("--visibility", visibility),
            ("--squash-merge-commit-message", squash_merge_commit_message),
        ),
    )
    _append_bool_flags(
        cmd, (("--accept-visibility-change-consequences", accept_visibility_change_consequences),)
    )
    _append_repeated_flags(cmd, "--add-topic", add_topic)
    _append_repeated_flags(cmd, "--remove-topic", remove_topic)
    _append_tri_bool_flags(
        cmd,
        (
            ("--allow-forking", allow_forking),
            ("--allow-update-branch", allow_update_branch),
            ("--delete-branch-on-merge", delete_branch_on_merge),
            ("--enable-advanced-security", enable_advanced_security),
            ("--enable-auto-merge", enable_auto_merge),
            ("--enable-discussions", enable_discussions),
            ("--enable-issues", enable_issues),
            ("--enable-merge-commit", enable_merge_commit),
            ("--enable-projects", enable_projects),
            ("--enable-rebase-merge", enable_rebase_merge),
            ("--enable-secret-scanning", enable_secret_scanning),
            (
                "--enable-secret-scanning-push-protection",
                enable_secret_scanning_push_protection,
            ),
            ("--enable-squash-merge", enable_squash_merge),
            ("--enable-wiki", enable_wiki),
            ("--template", template),
        ),
    )
    return cmd


def repo_archive_args(
    repository: str | None = None, *, yes: bool = False, unarchive: bool = False
) -> list[str]:
    """CLI arguments for `gh repo archive` or `gh repo unarchive` pass-through."""
    verb = "unarchive" if unarchive else "archive"
    cmd = [CONST_GH_CLI, "repo", verb]
    if repository:
        cmd.append(repository)
    _append_bool_flags(cmd, (("--yes", yes),))
    return cmd


def repo_rename_args(
    new_name: str | None = None, *, repo: str | None = None, yes: bool = False
) -> list[str]:
    """CLI arguments for `gh repo rename` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "rename"]
    if new_name:
        cmd.append(new_name)
    _append_str_flags(cmd, (("--repo", repo),))
    _append_bool_flags(cmd, (("--yes", yes),))
    return cmd


def repo_autolink_list_args(
    *,
    repo: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh repo autolink list` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "autolink", "list"]
    _append_str_flags(cmd, (("--repo", repo),))
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def repo_autolink_view_args(
    autolink_id: str,
    *,
    repo: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh repo autolink view` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "autolink", "view", autolink_id]
    _append_str_flags(cmd, (("--repo", repo),))
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def repo_autolink_create_args(
    key_prefix: str,
    url_template: str,
    *,
    repo: str | None = None,
    numeric: bool = False,
) -> list[str]:
    """CLI arguments for `gh repo autolink create` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "autolink", "create", key_prefix, url_template]
    _append_str_flags(cmd, (("--repo", repo),))
    _append_bool_flags(cmd, (("--numeric", numeric),))
    return cmd


def repo_autolink_delete_args(
    autolink_id: str, *, repo: str | None = None, yes: bool = False
) -> list[str]:
    """CLI arguments for `gh repo autolink delete` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "autolink", "delete", autolink_id]
    _append_str_flags(cmd, (("--repo", repo),))
    _append_bool_flags(cmd, (("--yes", yes),))
    return cmd


def repo_deploy_key_list_args(
    *,
    repo: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh repo deploy-key list` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "deploy-key", "list"]
    _append_str_flags(cmd, (("--repo", repo),))
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def repo_deploy_key_add_args(
    key_file: str,
    *,
    repo: str | None = None,
    allow_write: bool = False,
    title: str | None = None,
) -> list[str]:
    """CLI arguments for `gh repo deploy-key add` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "deploy-key", "add", key_file]
    _append_str_flags(cmd, (("--repo", repo), ("--title", title)))
    _append_bool_flags(cmd, (("--allow-write", allow_write),))
    return cmd


def repo_deploy_key_delete_args(key_id: str, *, repo: str | None = None) -> list[str]:
    """CLI arguments for `gh repo deploy-key delete` pass-through."""
    cmd = [CONST_GH_CLI, "repo", "deploy-key", "delete", key_id]
    _append_str_flags(cmd, (("--repo", repo),))
    return cmd


def ruleset_list_args(
    *,
    limit: int | None = None,
    org: str | None = None,
    parents: bool | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh ruleset list` pass-through."""
    cmd = [CONST_GH_CLI, "ruleset", "list"]
    _append_str_flags(
        cmd,
        (
            ("--limit", str(limit) if limit is not None else None),
            ("--org", org),
            ("--repo", repo),
        ),
    )
    _append_tri_bool_flags(cmd, (("--parents", parents),))
    return cmd


def ruleset_view_args(
    ruleset_id: str | None = None,
    *,
    org: str | None = None,
    parents: bool | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh ruleset view` pass-through."""
    cmd = [CONST_GH_CLI, "ruleset", "view"]
    if ruleset_id:
        cmd.append(ruleset_id)
    _append_str_flags(cmd, (("--org", org), ("--repo", repo)))
    _append_tri_bool_flags(cmd, (("--parents", parents),))
    return cmd


def ruleset_check_args(
    branch: str | None = None, *, default: bool = False, repo: str | None = None
) -> list[str]:
    """CLI arguments for `gh ruleset check` pass-through."""
    cmd = [CONST_GH_CLI, "ruleset", "check"]
    if branch:
        cmd.append(branch)
    _append_bool_flags(cmd, (("--default", default),))
    _append_str_flags(cmd, (("--repo", repo),))
    return cmd


def variable_list_args(
    *,
    env: str | None = None,
    org: str | None = None,
    repo: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh variable list` pass-through."""
    cmd = [CONST_GH_CLI, "variable", "list"]
    _append_str_flags(cmd, (("--env", env), ("--org", org), ("--repo", repo)))
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def variable_get_args(
    name: str,
    *,
    env: str | None = None,
    org: str | None = None,
    repo: str | None = None,
    json_fields: str | None = None,
    jq_expr: str | None = None,
    template: str | None = None,
) -> list[str]:
    """CLI arguments for `gh variable get` pass-through."""
    cmd = [CONST_GH_CLI, "variable", "get", name]
    _append_str_flags(cmd, (("--env", env), ("--org", org), ("--repo", repo)))
    cmd.extend(gh_output_flags(json_fields=json_fields, jq_expr=jq_expr, template=template))
    return cmd


def variable_set_args(
    name: str,
    *,
    body: str | None = None,
    env: str | None = None,
    env_file: str | None = None,
    org: str | None = None,
    repos: Sequence[str] | None = None,
    visibility: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh variable set` pass-through."""
    cmd = [CONST_GH_CLI, "variable", "set", name]
    _append_str_flags(
        cmd,
        (
            ("--body", body),
            ("--env", env),
            ("--env-file", env_file),
            ("--org", org),
            ("--visibility", visibility),
            ("--repo", repo),
        ),
    )
    if repos:
        cmd.extend(["--repos", ",".join(repos)])
    return cmd


def variable_delete_args(
    name: str,
    *,
    env: str | None = None,
    org: str | None = None,
    repo: str | None = None,
) -> list[str]:
    """CLI arguments for `gh variable delete` pass-through."""
    cmd = [CONST_GH_CLI, "variable", "delete", name]
    _append_str_flags(cmd, (("--env", env), ("--org", org), ("--repo", repo)))
    return cmd


def org_list_args(*, limit: int | None = None) -> list[str]:
    """CLI arguments for `gh org list` pass-through."""
    cmd = [CONST_GH_CLI, "org", "list"]
    _append_str_flags(cmd, (("--limit", str(limit) if limit is not None else None),))
    return cmd
