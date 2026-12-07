# data-dir-gitignore Specification

## Purpose

Ensure relative repository data directories created by devops-cli ignore themselves with `.data/.gitignore` while preserving custom `.gitignore` files and skipping absolute or user-level data roots.

## Requirements

### Requirement: Relative repository data directories ignore themselves with gitignore
When resolving a path under a relative `data.dir` of the main worktree, `resolve_data_path` SHALL ensure `<data_root>/.gitignore` exists using exclusive creation (`open(..., "x")`) with `# Automatically created by devops-cli.\n*\n`, cached per process. It SHALL keep existing `.gitignore` files untouched and skip absolute paths, `DEVOPS_CLI_DATA_DIR`, and `user_data_root()`.

#### Scenario: New git repository with relative data path
- **WHEN** `resolve_data_path(Path(".data/cache"), start_path=repo)` runs on a git repository with no `.data/.gitignore` and a file is written under `.data/cache/`
- **THEN** `.data/.gitignore` contains `*` and `git -C <repo> status --porcelain --untracked-files=all` produces empty output

#### Scenario: Existing custom data gitignore is preserved
- **WHEN** `.data/.gitignore` already exists with custom bytes before `resolve_data_path` runs
- **THEN** `.data/.gitignore` retains its exact bytes

#### Scenario: Absolute data directory and untrusted review root create no gitignore
- **WHEN** `DEVOPS_CLI_DATA_DIR` is set to an absolute path or `reads_untrusted_trees()` is active
- **THEN** `resolve_data_path` writes no `.gitignore` under that root

### Requirement: Clone scratch steps and scanner initialization respect data gitignore rules
The roadmap implement and fix-checks clone scratch steps SHALL write `.data/.gitignore` before creating `.data/agent/scratch`. `OsvScanner` SHALL compute its default snapshot digest lazily on property access rather than during `__init__`.

#### Scenario: Clone scratch steps create data gitignore
- **WHEN** the roadmap implement or fix-checks step prepares `.data/agent/scratch` in a clone
- **THEN** `clone.path / ".data/.gitignore"` exists and contains `*`

#### Scenario: Importing scanner registry does not create data gitignore eagerly
- **WHEN** `ScannerRegistry(auto_load_defaults=True)` instantiates `OsvScanner()`
- **THEN** `get_or_compute_snapshot_digest()` is not called until `.snapshot_digest` is accessed
