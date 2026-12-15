## ADDED Requirements

### Requirement: Prune removes merged worktrees with their local branches
`prune_worktrees` SHALL treat a clean, unlocked managed worktree as merged when its tip is an ancestor of `origin/main` or heads a merged pull request, and SHALL delete the removed worktree's local branch (except `main` or `master`) when `confirm=True`.

#### Scenario: Ancestor and squash-merged worktrees lose their branches while locked, unmerged, dirty, and outside worktrees stay
- **WHEN** `prune_worktrees(..., confirm=True)` runs on a repository with ancestor-merged, squash-merged, locked, unmerged, dirty, and outside-managed-root worktrees
- **THEN** only the ancestor-merged and squash-merged managed worktrees and their local branches are removed

### Requirement: Prune ages out old scratch entries
`devops repos worktrees prune` SHALL accept `--scratch-max-age` (default `7d`), listing old entries under `.data/agent/scratch` with sizes in `--dry-run`/preview and removing them under `--confirm` while keeping younger entries and paths outside `.data/agent/scratch`.

#### Scenario: Dry-run and confirm age out old scratch entries
- **WHEN** `devops repos worktrees prune --dry-run --scratch-max-age 14d` and `--confirm --scratch-max-age 14d` run against `.data/agent/scratch` holding a 30-day entry, a fresh entry, and a sibling outside `.data/agent/scratch`
- **THEN** `--dry-run` lists the 30-day entry with its size without deleting it, and `--confirm` deletes only the 30-day entry

### Requirement: Pre-commit hook rejects untracked root files
`.pre-commit-config.yaml` SHALL define local hook `root-untracked-files` (`pass_filenames: false`, `always_run: true`) using `git ls-files --others --exclude-standard` to fail when any non-ignored untracked file exists at the repository root.

#### Scenario: Planted root file fails hook and passes once moved to scratch
- **WHEN** a repository holds an untracked root file and an ignored root file
- **THEN** `root-untracked-files` exits 1 naming only the untracked root file, and exits 0 after moving the file under `.data/agent/scratch/`
