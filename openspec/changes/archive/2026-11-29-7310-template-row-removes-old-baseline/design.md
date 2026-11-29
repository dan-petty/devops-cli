# Design

## Decisions
- Pass the default branch head's `tree.sha` as `base_tree` to `POST /repos/{repo}/git/trees` with all baseline files missing from the default branch, while using the existing template branch head (when open) as parent commit. This drops files removed from newer baselines and restores default-branch text for non-baseline paths in one tree request.
- Compare `recursive=1` trees of both heads during planning and confirmation so dropped template-only files report `remove <path>` and never trigger writes when `confirm` is false.
- Add `ci/repository-template` as an exact third alternative in `.pre-commit-config.yaml`'s `branch-name` `--pattern` without weakening general branch naming rules.

## Rejected alternatives
- Sending `sha: null` tree entries for deletions: unsupported by the existing fake GitHub API and unnecessary when building over the default branch `base_tree`.
- Renaming `ci/repository-template` to `<type>/<issue>-<slug>`: target repositories have no local issue for onboarding and renaming orphans open template PRs.
- Scanning PR changed files instead of commit trees: PR file lists are capped and cannot distinguish branch-only files from default-branch files.
