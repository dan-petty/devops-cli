# Design

## Decisions

- **A checkout with no `uv.lock` gets the `pre-commit` on PATH.** The runner image builds FROM the devtools image, which holds `pre-commit` and gets its updates through Renovate. A run on 2026-12-01 of the devtools `pre-commit` 4.7.0 on `dan-petty/vibes`, in an environment with only `HOME`, `PATH` and `PRE_COMMIT_HOME`, installed the hooks and passed both stages. The worktree stayed clean.
- **A checkout with `uv.lock` keeps `uv run --frozen pre-commit`.** It keeps the `pre-commit` and the Python of its own lock (#6557).
- **The command reads the lock state of the checkout itself.** `pre_commit_command` takes the checkout, so the hooks step and the pre-push check cannot disagree.
- **The agent can add or remove `uv.lock`.** This only picks one of the two programs. Each is a child with no token, and the trusted configuration of the default branch stays in force.
- **A hook with `language_version: python3` runs on the Python of the image `pre-commit` (3.14).** A repository that needs another version names it in the hook. The image holds each interpreter that #7924 added.

## Rejected alternatives

- **`uv tool run --from pre-commit==<version>`, with the version in a constant of the source.** It copies a pin of the package manager into the source, which a person must keep in step. The runner module holds no tool version (#5585). It also downloads a program that the image holds.
- **`uv tool run pre-commit` with no version.** The Job would take whatever the package index gives on that day.
- **Require a `uv.lock` and a `dev` group in each managed repository.** A repository with hooks and no Python environment of its own then gets no build.
- **Run `uv sync` for a checkout with no lock.** It writes `uv.lock`, and the step refuses a dirty worktree.

## Limits

A repository with no `uv.lock` and no toolchain declaration runs only its hooks. A step that names a test form still runs `uv run pytest --collect-only`. In a project with no `uv.lock`, that command writes one. This change does not cover it (#7999).
