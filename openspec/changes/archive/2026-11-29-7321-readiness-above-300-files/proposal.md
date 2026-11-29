# Proposal: #7321

## Why
`devops pr check-readiness` and `devops pr ready` read changed files from GitHub's compare response, which caps `files` at `CONST_GITHUB_COMPARE_FILES_LIMIT` (300). Any pull request that changes more than 300 files (for example #7317 with 503 files) stays blocked as possibly truncated even when local git holds its commits.

## What Changes
- Complete a truncated `CompareFiles` result in `src/devops_cli/github/merge_readiness.py` with `complete_compare_files`, calling `list_changed_files(repo_root, compared.merge_base, head)` (`git diff --name-status -z --find-renames <merge-base>...<head> --`).
- Map local `ChangedFile` entries into `PullRequestFile` items (`deleted` -> `removed`, preserving `old_path` as `previous_filename`).
- Apply `complete_compare_files` in both `read_changed_files` (`assess_merge_readiness`) and `read_draft` (`src/devops_cli/roadmap/implement/implement_pull.py`), keeping `truncated=True` when the local diff yields no files.

## Capabilities
- `pr-merge-readiness`: Complete compare answers at GitHub's 300-file limit from the local three-dot diff at the compare's merge base.

## Impact
- `src/devops_cli/github/merge_readiness.py`
- `src/devops_cli/roadmap/implement/implement_pull.py`
- `tests/github/test_merge_readiness.py`
- `tests/commands/test_pr.py`

## Feasibility
`get_compare_files` already returns `merge_base` (`src/devops_cli/github/client.py`), and `list_changed_files` in `src/devops_cli/git/operations.py` runs `git diff --name-status -z --find-renames <base>...<head> --` through `run_subprocess`.

## Existing Tool Considered
git, already invoked through `list_changed_files` in `src/devops_cli/git/operations.py`, supplies the full NUL-delimited `--name-status` three-dot diff without new dependencies. Alternatives (`gh`/GitHub `/pulls/{n}/files`) read stale base commits (#2530) or add workflow/SDK dependencies. Estimated cost: ~15k tokens and 1 hour for glue mapping, tests, and OpenSpec updates.
