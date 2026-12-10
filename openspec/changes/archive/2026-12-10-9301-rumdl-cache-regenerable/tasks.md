# Tasks

## 1. The rumdl cache is regenerable

Kind: behavior. Reads: `src/devops_cli/git/worktree_inventory.py`. Changes: `src/devops_cli/config/constants.py`, `tests/git/test_repos_worktrees_reclaim_scope.py`.

- [x] 1.1 Write the test first, and see it fail. `tests/git/test_repos_worktrees_reclaim_scope.py` runs `devops repos worktrees prune --confirm` on a clean worktree of a merged pull request. Its only ignored files are the files that rumdl writes in `.rumdl_cache/`, at the root or in `docs/adr/`. The test expects the worktree removed. One more case of the data test puts a file in `.data/agent/notes/rumdl_cache/`. That case passes on the base too, and it keeps a look-alike name as data.
  - Verification: `$ uv run pytest -n 4 tests/git/test_repos_worktrees_reclaim_scope.py`
- [x] 1.2 `CONST_WORKTREE_REGENERABLE_PATHSPECS` excludes `:(exclude,glob)**/.rumdl_cache/**`.
  - Verification: `$ uv run pytest -n 4 tests/git`

## 2. The checks of the repository

Kind: other (checks). Changes: no file.

- [x] 2.1 `devops docs generate` changes no page, and `devops docs check` passes.
  - Verification: `$ uv run devops docs generate && git diff --exit-code -- docs/ && uv run devops docs check`
- [x] 2.2 The full gate of the repository passes.
  - Verification: `$ make lint`
- [x] 2.3 The suite passes with the coverage floor.
  - Verification: `$ make test`

## Criteria

- Group 1: `devops repos worktrees prune` removes a clean worktree of a merged pull request whose only ignored files are in `.rumdl_cache/`, and a test proves it.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
