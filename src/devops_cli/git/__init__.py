"""Git repository operations, remote tracking, and branch management subsystem."""

from __future__ import annotations

from devops_cli.git.operations import (
    clone_repo,
    create_branch,
    delete_merged_branches,
    fetch_all,
    fetch_all_remotes,
    get_latest_git_tag,
    gone_upstream_branch,
    is_git_clean,
    iter_workspace_repos,
    list_branches,
    parse_clone_destination,
    pull_tracking,
)

__all__ = [
    "clone_repo",
    "create_branch",
    "delete_merged_branches",
    "fetch_all",
    "fetch_all_remotes",
    "get_latest_git_tag",
    "gone_upstream_branch",
    "is_git_clean",
    "iter_workspace_repos",
    "list_branches",
    "parse_clone_destination",
    "pull_tracking",
]
