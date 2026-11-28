# Design

## Decisions

- Add `":(exclude).data/agent/scratch"` to `CONST_WORKTREE_REGENERABLE_PATHSPECS` in `src/devops_cli/config/constants.py` so agent scratch files under `.data/agent/scratch/` do not block `worktrees prune` or `worktrees add` reclaim, while files under `.data/agent/notes/` or root dotfiles remain counted as ignored data.
- Add `ignored_data_files(worktree_dir: Path) -> tuple[str, ...] | None` in `src/devops_cli/git/worktree_inventory.py` returning the sorted relative paths reported by `git ls-files --others --ignored --exclude-standard -z`, and delegate `count_ignored_data_files` to it to preserve the existing helper API.
- Format up to three offending ignored paths in `scope_refusal` (`holds {count} ignored data file{plural}: {files}`, with `, ... (+N more)` when more than three exist), keeping `"holds 1 ignored data file"` intact while naming each offending file for small sets.

## Rejected alternatives

- Add an option or print ignored files without removing `.data/agent/scratch`: still forces manual `git worktree remove --force` on every agent worktree.
- Force-remove every worktree with ignored files: risks deleting real unregenerable ignored files such as `.env.local` or notes.
