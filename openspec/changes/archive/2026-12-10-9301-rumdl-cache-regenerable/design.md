# Design

## Context

- `ignored_data_files` (`src/devops_cli/git/worktree_inventory.py:246-279`) runs one `git ls-files --others --ignored --exclude-standard -z -- . <pathspecs>` with `CONST_WORKTREE_REGENERABLE_PATHSPECS`, and each file that the call lists is data.
- `scope_refusal` (`src/devops_cli/git/worktree_inventory.py:295`) refuses a worktree that holds a data file. `devops repos worktrees prune` and the reclaim of `devops repos worktrees add` both ask it (#6435).
- The tuple excludes `.ruff_cache`, `.mypy_cache`, `.pytest_cache`, `.hypothesis`, `__pycache__`, `.venv` and `node_modules` at any depth with `:(exclude,glob)**/<name>/**`.

## Decisions

- Add `:(exclude,glob)**/.rumdl_cache/**` to `CONST_WORKTREE_REGENERABLE_PATHSPECS`, in the group of the caches of the other tools. The form matches the entries of `.ruff_cache` and `.mypy_cache`. Thus the cache is regenerable at any depth: at the root of a checkout, and in a subfolder. On 2026-12-10 the main checkout also held `docs/adr/.rumdl_cache/` of rumdl 0.3.10.
- The test runs `devops repos worktrees prune --confirm` on a merged worktree that holds only files that rumdl writes: `.rumdl_cache/.gitignore` with `*`, `CACHEDIR.TAG`, `workspace_index.bin` and one `0.3.11/<hash>.json`. One case puts the cache at the root, and one case puts it in `docs/adr/`. The `.gitignore` of the worktree does not name the folder. Thus git hides the folder only through the `.gitignore` of rumdl, as in a real checkout.
- One more case of the test of a worktree that holds data puts a file in `.data/agent/notes/rumdl_cache/`. The pathspec does not match that name, so prune refuses the worktree.

## Rejected alternatives

- Set the cache-directory option of rumdl (`cache-dir` in `.rumdl.toml`, `--cache-dir` or `RUMDL_CACHE_DIR`) to a path under `.data/cache/`, which the tuple already excludes. Rejected: the option does not remove a `.rumdl_cache/` folder that a checkout already holds. Also, the two hooks read two configuration files (`.rumdl.toml`, and `.rumdl-adr.toml` through `--config`), so both files must hold the option.
- Treat each folder that holds a `CACHEDIR.TAG` (Cache Directory Tagging Specification) as regenerable. Rejected for this change: one `git ls-files` call cannot express the rule. The reader would need a second pass over the list of files. The rule would also change the scope for each tool that writes a tag. The explicit list keeps one rule that the spec names path by path.

## Risks / Trade-offs

- A file that a person puts in `.rumdl_cache/` is no longer data. Prune can remove it with the worktree. The folder holds `*` in its own `.gitignore`, and rumdl owns it. Thus no workflow keeps a file there.
