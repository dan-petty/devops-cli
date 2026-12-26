# Design

## Decisions

- **The origin decides, not the folder.** A clone can be in any folder under `repos/`. `get_repo_origin_name` reads the origin, and the check ignores the letter case, as GitHub does.
- **The step reads the hook folder first.** It installs only when a type is missing, so a start does no work for a clone in order. `git rev-parse --git-path hooks` names the folder, because `core.hooksPath` and a linked worktree move it.
- **A type with no value is `pre-commit`.** `pre-commit install` installs that one type for a configuration with no `default_install_hook_types`.

## Rejected alternatives

- **The hooks in `devops repos clone`.** Rejected: a clone that `git clone` made stays without hooks. The start covers both.
- **Each clone under `repos/`.** Rejected: the hooks of a repository run its code on each commit, so a clone of another owner needs a request of a person.

## Risks / Trade-offs

- `uv run pre-commit install` makes the environment of a clone that has none, so the first start with many new clones takes longer. A clone that does not end in time gives a warning, and the next start tries again.
