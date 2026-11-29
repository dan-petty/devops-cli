# Proposal: #7311

## Why
`devops openspec new`, `devops openspec archive`, and `devops openspec check` resolve the outer workspace root through `find_worktree_root()` when run inside a linked worktree of another repository below a workspace checkout (#7311). As a result, `devops openspec new` writes change folders in the outer `devops-cli` checkout and `archive` and `check` read the outer checkout instead of the linked worktree. In addition, `devops openspec new --repo <owner/repo>` does not check whether the origin remote of the working checkout matches `<owner/repo>`.

## What Changes
- Switch `devops openspec new`, `devops openspec archive`, and `devops openspec check` to `find_gate_root()`, so each operates on the nearest checkout that holds the current working directory (including linked worktrees below a workspace).
- Keep `devops openspec regenerate` on `find_worktree_root()`.
- Add a pre-write guard in `devops openspec new` when `--repo` is provided: read `get_repo_origin_name(root)` and exit 1 before writing if the checkout has no `origin` remote or its `origin` differs from `--repo`.
- Update the docstring of `find_gate_root()` in `src/devops_cli/core/repo.py` to note its use by checkout-scoped commands.

## Capabilities
- `openspec-scaffold`: resolve working checkout via `find_gate_root()` and guard `--repo` against checkout `origin` before writing.
- `openspec-archive`: archive from the working checkout via `find_gate_root()`.
- `openspec-check`: validate the working checkout via `find_gate_root()`.

## Impact
- `src/devops_cli/commands/openspec.py`: switch `new`, `archive`, and `check` root resolution and guard `--repo`.
- `src/devops_cli/core/repo.py`: clarify `find_gate_root()` docstring.
- `src/devops_cli/lang/en/errors.py`: add OpenSpec `--repo` origin error templates.
- `tests/openspec/`: add regression tests for linked worktrees and `--repo` origin checks.

## Feasibility
Confirmed against `src/devops_cli/commands/openspec.py`, `src/devops_cli/core/repo.py`, and issue #7311 reproduction. `find_gate_root()` already resolves the nearest checkout holding `.git` without spawning a subprocess.

## Existing Tool Considered
Fission-AI/OpenSpec (`https://github.com/Fission-AI/OpenSpec`, MIT, maintained) is already in use for scaffold generation, archiving, and spec validation. This wrapper retains the existing CLI integration and fixes root resolution plus `--repo` origin validation rather than building a replacement tool.
