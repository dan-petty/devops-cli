## MODIFIED Requirements

### Requirement: Ignored data files keep a worktree
`devops repos worktrees prune` SHALL refuse a worktree that holds ignored data files outside regenerable paths, SHALL name the count and offending file(s) in the refusal, and SHALL read no pull request for it. When git cannot list or warns on ignored files, prune SHALL refuse saying the count is unknown.

#### Scenario: A scratch note
- **WHEN** a clean worktree under the managed folder at a merged head holds `.venv/x`, `src/pkg/__pycache__/m.pyc`, `.pytest_cache/v` and `.data/agent/notes/note.md`
- **THEN** the preview refuses the worktree with `holds 1 ignored data file: .data/agent/notes/note.md`, and `--confirm` leaves the directory and note in place

#### Scenario: A local environment file
- **WHEN** a clean worktree under the managed folder at a merged head holds `.env.local`, which `.gitignore` hides
- **THEN** `prune --confirm` refuses the worktree with `holds 1 ignored data file: .env.local` and the file still exists

#### Scenario: Git cannot list the ignored files
- **WHEN** the `.git` file of a worktree under the managed folder is broken
- **THEN** `prune --confirm` refuses the worktree with a reason that names `git ls-files`, and GitHub receives no request for it

#### Scenario: Git cannot open a directory
- **WHEN** a worktree under the managed folder holds `.data/agent/notes/dist/note.md`, and git has no permission to open `.data/agent/notes/dist`
- **THEN** the scope rule refuses the worktree with a reason that names `git ls-files`

### Requirement: Prune checks the scope again before each removal
`devops repos worktrees prune --confirm` without `--force` SHALL ask the scope rule again right before it removes each worktree, and SHALL refuse a worktree that holds ignored data files at that time.

#### Scenario: A data file written after the decision
- **WHEN** a clean worktree under the managed folder at a merged head holds no data file when prune decides it, and an agent writes `.data/agent/notes/note.md` in it while prune reads GitHub
- **THEN** `prune --confirm` refuses the worktree with `holds 1 ignored data file: .data/agent/notes/note.md`, and the note still exists

### Requirement: Regenerable paths hold no data
The count of ignored data files SHALL exclude regenerable caches, build outputs, and agent scratch: `dist`, `build`, `htmlcov`, `.data/cache`, `.data/rag`, `.data/agent/scratch`, coverage outputs under `.data/` and root, and `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache`, `.hypothesis`, and `node_modules` at any depth.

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

### Requirement: Force removes a worktree that the scope refuses
`devops repos worktrees prune --confirm --force` SHALL remove a worktree that the scope refuses: a worktree outside the managed folder and a worktree that holds ignored data files. It SHALL keep the main worktree and the worktree that holds the current directory.

#### Scenario: Force removes a worktree with a scratch note
- **WHEN** the current directory is inside one worktree, and the user runs prune with `--confirm --force` on another worktree that holds `.data/agent/notes/note.md`
- **THEN** the worktree with the note is gone, and the main worktree and the worktree of the current directory stay
