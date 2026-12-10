## MODIFIED Requirements

### Requirement: Regenerable paths hold no data
The count of ignored data files SHALL exclude regenerable caches, build outputs, and agent scratch: `dist`, `build`, `htmlcov`, `.data/cache`, `.data/rag`, `.data/agent/scratch`, coverage outputs under `.data/` and root, and `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `.rumdl_cache`, `.hypothesis`, and `node_modules` at any depth.

#### Scenario: Only caches
- **WHEN** a clean worktree under the managed folder at a merged head holds only `.venv/x`, `src/pkg/__pycache__/m.pyc` and `.pytest_cache/v`
- **THEN** `prune --confirm` removes it and reports it as removed

#### Scenario: Agent scratch and caches
- **WHEN** a clean worktree under the managed folder at a merged head holds only `.data/agent/scratch/`, `.data/rag/`, and `.hypothesis/` files
- **THEN** `prune --confirm` removes it and reports it as removed

#### Scenario: Nested virtual environment
- **WHEN** a worktree holds ignored files only under `sub/project/.venv`
- **THEN** `count_ignored_data_files` returns 0, and `devops repos worktrees prune` without `--confirm` previews a merged worktree holding only `sub/project/.venv` as removable

#### Scenario: Data file beside a nested virtual environment
- **WHEN** a worktree holds an ignored file in `.data/agent/notes/` and an ignored file in `sub/project/.venv`
- **THEN** `count_ignored_data_files` returns 1

#### Scenario: Nested build directory is data
- **WHEN** a worktree holds an ignored file in `sub/project/build/`
- **THEN** `count_ignored_data_files` returns 1

#### Scenario: Only the data cache
- **WHEN** a clean worktree under the managed folder at a merged head holds only `.data/cache/x`
- **THEN** `prune --confirm` removes it

#### Scenario: A note named like coverage output
- **WHEN** a worktree under the managed folder holds `.coverage`, `.coverage.host.1`, `.data/.coverage`, `.data/.coverage.host.2` and `.data/agent/notes/.coverage-notes.md`, which `.gitignore` hides
- **THEN** the scope rule refuses the worktree with `holds 1 ignored data file: .data/agent/notes/.coverage-notes.md`

#### Scenario: Only the rumdl cache
- **WHEN** a clean worktree under the managed folder at a merged head holds only `.rumdl_cache/.gitignore` with `*`, `.rumdl_cache/CACHEDIR.TAG`, `.rumdl_cache/workspace_index.bin` and `.rumdl_cache/0.3.11/<hash>.json`, at the root or in `docs/adr/`, and the `.gitignore` of the worktree does not name `.rumdl_cache`
- **THEN** `prune --confirm` removes it and reports it as removed
