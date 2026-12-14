# Proposal: #9209 — Read cited path commit times from the refine clone

## Why

On each refine round, `GitHubRoadmapStore.path_changed_at` queried GitHub's commits API (`gh api repos/{repo}/commits?path=...&per_page=1`) for each cited path, sending over 5,000 core API requests per day even though `_run_refine_adapter` already maintains an up-to-date local lane clone for that round.

## What Changes

- Add optional `clone_path: Path | None = None`, `clone_path` property, and `set_clone_path` on `GitHubRoadmapStore` (`src/devops_cli/roadmap/stores/github_store.py`).
- When `clone_path` is set, read the committer timestamp of the newest commit on `path` via `git --literal-pathspecs log -1 --format=%cI <ref> -- <path>` (using `refs/remotes/origin/HEAD` when present, else `HEAD`), keeping the per-store `_path_changes` cache and returning `None` on empty output.
- Keep the existing GitHub commits API fallback when `clone_path` is `None`.
- Attach the lane clone in `_run_refine_adapter` (`src/devops_cli/roadmap/run.py`) before calling `plan_refine`.

## Capabilities

### New Capabilities

- `refine-clone-commit-times`: resolves cited path commit timestamps from the local refine lane clone with literal pathspecs and falls back to the GitHub API when no clone is attached.
