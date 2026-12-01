# Design

## Decisions

- **devops-cli changes, not the managed repository: the hooks step uses `uv tool run --from pre-commit==4.7.0 pre-commit` when the checkout has no `uv.lock`.**: The managed repository needs no lock file and no dev group, and `uv tool run` reads no project lock.
- **The step keeps `uv run --frozen pre-commit` when the checkout holds `uv.lock`.**: The locked checkout already works and keeps the pre-commit version of its own lock.
- **The isolated environment uses the version that devops-cli pins in its dev group, held in the new constant `CONST_PRE_COMMIT_TOOL_VERSION`.**: The project pins and tests this version, and the checkout has no lock to give one.
- **`pre_commit_command` takes a `locked` option and `scoped_checks` passes it, so the hooks step and the scoped pre-push check use the same command.**: Both build the same `pre-commit` command line, and a pre-push check that still used `--frozen` would fail on the same checkout.
- **The existing tests expect the command that fits their checkout, and the shared `make_checkout` gets no `uv.lock`.**: A lock in the shared fixture would change the file list of many other tests, and a test of an unlocked checkout is the case that the issue needs.
- **`bootstrap_checkout` gets no `uv sync` for a checkout with no lock.**: A sync writes a lock file and does not install pre-commit from optional dependencies.

## Rejected alternatives

- **The repository commits `uv.lock` and a `dev` group.**: It forces each managed repository to adopt a lock; the issue body says dan-petty/vibes declares its tools in `[project.optional-dependencies]`.
- **Run `uv sync` in `bootstrap_checkout` for a checkout with no lock.**: src/devops_cli/roadmap/runner_tools.py:427:`if (checkout / _UV_LOCK).is_file():` guards the sync, and a sync would write `uv.lock` and still not install pre-commit from optional dependencies.
- **Use the latest pre-commit with no pin.**: `pyproject.toml` pins `"pre-commit==4.7.0",` in the dev group; an unpinned tool changes with no code change.
- **Add a `uv.lock` file to the shared `make_checkout` fixture so the old tests keep their expected command.**: tests/support/implement_step.py:def make_checkout builds the checkout for many test calls in `tests/roadmap/implement`, and a new file changes their commits and diffs.

## Security

The hooks step for a checkout with no `uv.lock` runs `uv tool run --from pre-commit==4.7.0`. This fetches one pinned package from the public package index, a path the Job perimeter already admits. It adds no new host and no secret. The pin matches the dev group in `pyproject.toml`, and the plan does not change `pyproject.toml`. A person must confirm that the pinned version stays in step with the dev group when Renovate bumps it. The tests in `tests/roadmap/implement/test_roadmap_implement_hooks.py` fail if the unlocked command drops the pinned version, uses an unpinned tool, or writes a lock file with `uv sync` or `uv lock`.
