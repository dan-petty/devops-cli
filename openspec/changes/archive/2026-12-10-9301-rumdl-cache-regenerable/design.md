# Design

## Context

- `ignored_data_files` (`src/devops_cli/git/worktree_inventory.py:246-279`) runs one `git ls-files --others --ignored --exclude-standard -z -- . <pathspecs>` with `CONST_WORKTREE_REGENERABLE_PATHSPECS`, and each file that the call lists is data.
- `scope_refusal` (`src/devops_cli/git/worktree_inventory.py:295`) refuses a worktree that holds a data file. `devops repos worktrees prune` and the reclaim of `devops repos worktrees add` both ask it (#6435).
- The tuple excludes `.ruff_cache`, `.mypy_cache`, `.pytest_cache`, `.hypothesis`, `__pycache__`, `.venv` and `node_modules` at any depth with `:(exclude,glob)**/<name>/**`.

## Decisions

- Add `:(exclude,glob)**/.rumdl_cache/**` to `CONST_WORKTREE_REGENERABLE_PATHSPECS`, in the group of the caches of the other tools. The form matches the entries of `.ruff_cache` and `.mypy_cache`, so the cache is regenerable at any depth, and the files of the cache in the 181 kept worktrees stop counting as data without a further step.
- The test runs `devops repos worktrees prune --confirm` on a merged worktree that holds only the files that rumdl writes: `.rumdl_cache/.gitignore` with `*`, `.rumdl_cache/CACHEDIR.TAG` and one `.rumdl_cache/0.3.11/<hash>.json`. The `.gitignore` of the worktree does not name the folder, so git hides the folder only through the `.gitignore` of rumdl, as in a real checkout.

## Rejected alternatives

- Set the cache-directory option of rumdl (`cache-dir` in `.rumdl.toml`, `--cache-dir` or `RUMDL_CACHE_DIR`) to a path under `.data/cache/`, which the tuple already excludes. Rejected: the 181 worktrees that already hold `.rumdl_cache/` would still be refused, and a run of rumdl outside the hook, for example a manual `rumdl check`, would still write the default folder.
- Treat each folder that holds a `CACHEDIR.TAG` (Cache Directory Tagging Specification) as regenerable. Rejected for this change: one `git ls-files` call cannot express the rule, so the reader would need a second pass over the list of files, and the rule would change the scope for each tool that writes a tag. The explicit list keeps one rule that the spec names path by path.

## Risks / Trade-offs

- A file that a person puts in `.rumdl_cache/` is no longer data, and prune can remove it with the worktree. The folder holds `*` in its own `.gitignore`, and rumdl owns it, so no workflow keeps a file there.
